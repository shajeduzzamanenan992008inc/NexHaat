import { defineConfig, loadEnv, PluginOption, type ProxyOptions } from 'vite';
import react from '@vitejs/plugin-react';

const DEFAULT_DEV_FLASK_ORIGIN = 'http://127.0.0.1:5000';
const DEFAULT_PROXY_TIMEOUT_MS = 15_000;
const FALLBACK_COOLDOWN_MS = 10_000;
const EXPRESS_LOCAL_API_PREFIXES = ['/api/gemini', '/api/science', '/api/download/apk'];
const TRANSIENT_PROXY_ERROR_CODES = new Set([
  'ECONNREFUSED',
  'ECONNRESET',
  'ENOTFOUND',
  'EHOSTUNREACH',
  'ETIMEDOUT',
]);

function normalizeProxyOrigin(raw?: string): string | undefined {
  const trimmed = raw?.trim();
  if (!trimmed) return undefined;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      console.warn('[vite-proxy] Ignoring proxy origin with unsupported protocol.');
      return undefined;
    }
    if (parsed.username || parsed.password) {
      console.warn('[vite-proxy] Ignoring proxy origin containing embedded credentials.');
      return undefined;
    }
    return parsed.origin;
  } catch {
    console.warn('[vite-proxy] Ignoring invalid proxy origin URL.');
    return undefined;
  }
}

function parseProxyTimeout(raw?: string): number {
  const parsed = Number.parseInt(raw?.trim() ?? '', 10);
  if (!Number.isFinite(parsed) || parsed <= 0) return DEFAULT_PROXY_TIMEOUT_MS;
  return Math.min(Math.max(parsed, 1_000), 120_000);
}

function isExpressLocalApiPath(url?: string): boolean {
  if (!url) return false;
  return EXPRESS_LOCAL_API_PREFIXES.some(
    (prefix) => url === prefix || url.startsWith(`${prefix}/`) || url.startsWith(`${prefix}?`),
  );
}

function createDevProxyConfig(options: {
  primaryOrigin?: string;
  fallbackOrigin?: string;
  timeoutMs: number;
  isDev: boolean;
}): Record<string, ProxyOptions> | undefined {
  const { primaryOrigin, fallbackOrigin, timeoutMs, isDev } = options;
  if (!isDev) return undefined;

  const activePrimary = primaryOrigin ?? fallbackOrigin;
  if (!activePrimary) return undefined;

  const activeFallback =
    primaryOrigin && fallbackOrigin && fallbackOrigin !== primaryOrigin
      ? fallbackOrigin
      : undefined;

  let primaryDownUntil = 0;

  const resolveTarget = (): string => {
    if (activeFallback && Date.now() < primaryDownUntil) {
      return activeFallback;
    }
    return activePrimary;
  };

  const buildRule = (ruleOptions: {
    errorCode: string;
    errorMessage: string;
    jsonError: boolean;
    bypass?: ProxyOptions['bypass'];
  }): ProxyOptions => ({
    target: activePrimary,
    changeOrigin: true,
    secure: false,
    timeout: timeoutMs,
    proxyTimeout: timeoutMs,
    router: activeFallback ? () => resolveTarget() : undefined,
    bypass: ruleOptions.bypass,
    configure: (proxy) => {
      proxy.on('error', (err, req, res) => {
        const errCode = (err as NodeJS.ErrnoException | undefined)?.code;
        if (activeFallback && errCode && TRANSIENT_PROXY_ERROR_CODES.has(errCode)) {
          primaryDownUntil = Date.now() + FALLBACK_COOLDOWN_MS;
        }
        if (res && 'headersSent' in res && !res.headersSent && typeof res.writeHead === 'function') {
          if (ruleOptions.jsonError) {
            const fallbackActive = Boolean(activeFallback && Date.now() < primaryDownUntil);
            res.writeHead(503, { 'Content-Type': 'application/json' });
            res.end(
              JSON.stringify({
                success: false,
                error: {
                  code: ruleOptions.errorCode,
                  message: fallbackActive
                    ? 'Primary backend is unavailable; retry will route to the configured fallback.'
                    : ruleOptions.errorMessage,
                },
              }),
            );
          } else {
            res.writeHead(503, { 'Content-Type': 'text/plain; charset=utf-8' });
            res.end(ruleOptions.errorMessage);
          }
        }
        // Keep dev proxy diagnostics safe: method/path/error code only, never target URLs or headers.
        const pathOnly = req?.url?.split('?')[0] ?? '/';
        console.warn(`[vite-proxy] ${req?.method ?? 'REQ'} ${pathOnly} failed (${errCode ?? 'PROXY_ERROR'}).`);
      });
    },
  });

  return {
    // Authoritative Flask API namespace (never bypassed to Express local handlers).
    '^/api/v1(?:/|$)': buildRule({
      errorCode: 'BACKEND_UNAVAILABLE',
      errorMessage: 'Flask backend is unavailable.',
      jsonError: true,
    }),
    // Forward remaining /api requests while keeping Express-owned AI, science, and APK routes local.
    '/api': buildRule({
      errorCode: 'BACKEND_UNAVAILABLE',
      errorMessage: 'Flask backend is unavailable.',
      jsonError: true,
      bypass: (req) => (isExpressLocalApiPath(req.url) ? req.url : undefined),
    }),
    '/auth': buildRule({
      errorCode: 'AUTH_BACKEND_UNAVAILABLE',
      errorMessage: 'Authentication backend is unavailable.',
      jsonError: true,
    }),
    '/media': buildRule({
      errorCode: 'MEDIA_BACKEND_UNAVAILABLE',
      errorMessage: 'Media backend is unavailable.',
      jsonError: false,
    }),
  };
}

// https://vitejs.dev/config/
export default defineConfig(async ({ mode, command }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const isDev = command === 'serve' || mode === 'development';
  const flaskApiOrigin = normalizeProxyOrigin(env.VITE_FLASK_API_ORIGIN);
  const configuredFallbackOrigin = normalizeProxyOrigin(env.VITE_FLASK_FALLBACK_ORIGIN);
  const fallbackOrigin =
    configuredFallbackOrigin ??
    (env.VITE_ENABLE_DEV_PROXY_FALLBACK === 'true' ? DEFAULT_DEV_FLASK_ORIGIN : undefined);
  const proxyTimeoutMs = parseProxyTimeout(env.VITE_PROXY_TIMEOUT_MS);

  const plugins: PluginOption[] = [react()];
  if (command === 'build') {
    const { VitePWA } = await import('vite-plugin-pwa');
    plugins.push(
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['favicon.svg', 'favicon.ico', 'logo.svg', 'apple-touch-icon.png', 'social-preview.png'],
        manifest: {
          id: '/',
          name: 'NexHaat Marketplace',
          short_name: 'NexHaat',
          description: "NexHaat is Bangladesh's premier hyper-local multivendor marketplace for fresh foods, groceries, electronics, and local products.",
          theme_color: '#060818',
          background_color: '#060818',
          display: 'standalone',
          start_url: '/',
          scope: '/',
          icons: [
            {
              src: '/pwa-192x192.png',
              sizes: '192x192',
              type: 'image/png',
              purpose: 'any',
            },
            {
              src: '/pwa-512x512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'any',
            },
            {
              src: '/pwa-maskable-512x512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          globPatterns: ['**/*.{js,css,html,ico,png,svg,woff,woff2}'],
          runtimeCaching: [
            {
              urlPattern: /^https:\/\/fonts\.googleapis\.com\/.*/i,
              handler: 'CacheFirst',
              options: {
                cacheName: 'google-fonts-cache',
                expiration: {
                  maxEntries: 10,
                  maxAgeSeconds: 60 * 60 * 24 * 365,
                },
                cacheableResponse: {
                  statuses: [0, 200],
                },
              },
            },
            {
              urlPattern: /^https:\/\/fonts\.gstatic\.com\/.*/i,
              handler: 'CacheFirst',
              options: {
                cacheName: 'gstatic-fonts-cache',
                expiration: {
                  maxEntries: 10,
                  maxAgeSeconds: 60 * 60 * 24 * 365,
                },
                cacheableResponse: {
                  statuses: [0, 200],
                },
              },
            },
          ],
        },
        devOptions: {
          enabled: env.VITE_PWA_DEV === 'true',
          type: 'module',
        },
      }),
    );
  }

  return {
    plugins,
    build: {
      rollupOptions: {
        output: {
          // Split large, route-independent vendors out of the entry chunk so the
          // first paint does not download Firebase and charting code.
          manualChunks: {
            'vendor-react': ['react', 'react-dom'],
            'vendor-firebase': ['firebase/app', 'firebase/auth', 'firebase/firestore'],
            'vendor-charts': ['recharts'],
          },
        },
      },
    },
    server: {
      host: '0.0.0.0',
      port: 3000,
      allowedHosts: true,
      hmr: false,
      proxy: createDevProxyConfig({
        primaryOrigin: flaskApiOrigin,
        fallbackOrigin,
        timeoutMs: proxyTimeoutMs,
        isDev,
      }),
    },
  };
});

