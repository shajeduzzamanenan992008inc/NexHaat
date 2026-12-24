/**
 * Centralized, typed, validated environment configuration for the Express server.
 *
 * Security invariants:
 * - Business logic and route handlers consume this module instead of reading
 *   `process.env` directly.
 * - Server-only secrets (e.g. `GEMINI_API_KEY`) must never be logged, echoed in
 *   API errors, or exposed via `VITE_*` variables.
 * - Missing optional provider credentials fail safely without inventing defaults.
 */

export type ServerNodeEnv = 'development' | 'production' | 'testing';

export interface ServerEnvConfig {
  readonly nodeEnv: ServerNodeEnv;
  readonly isProduction: boolean;
  readonly isTesting: boolean;
  readonly host: string;
  readonly port: number;
  readonly corsOriginsRaw: string | undefined;
  readonly geminiApiKey: string | undefined;
  readonly hasGeminiApiKey: boolean;
}

const DEFAULT_PORT = 3000;
const DEFAULT_HOST = '0.0.0.0';

function parseNodeEnv(raw?: string): ServerNodeEnv {
  const normalized = raw?.trim().toLowerCase();
  if (normalized === 'production') return 'production';
  if (normalized === 'test' || normalized === 'testing') return 'testing';
  return 'development';
}

function parsePort(raw?: string): number {
  const trimmed = raw?.trim();
  if (!trimmed) return DEFAULT_PORT;
  const parsed = Number.parseInt(trimmed, 10);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > 65535) {
    throw new Error('PORT must be an integer between 1 and 65535.');
  }
  return parsed;
}

function parseHost(raw?: string): string {
  const trimmed = raw?.trim();
  if (!trimmed) return DEFAULT_HOST;
  if (/[\s/\\]/.test(trimmed)) {
    throw new Error('HOST contains invalid characters.');
  }
  return trimmed;
}

function parseOptionalSecret(raw?: string): string | undefined {
  const trimmed = raw?.trim();
  return trimmed && trimmed.length > 0 ? trimmed : undefined;
}

/**
 * Parse and validate runtime configuration from an environment mapping.
 * Accepts an explicit record so unit tests never mutate global `process.env`.
 */
export function loadServerEnv(env: Record<string, string | undefined> = process.env): ServerEnvConfig {
  const nodeEnv = parseNodeEnv(env.NODE_ENV);
  const host = parseHost(env.HOST);
  const port = parsePort(env.PORT);
  const corsOriginsRaw = parseOptionalSecret(env.EXPRESS_CORS_ORIGINS);
  const geminiApiKey = parseOptionalSecret(env.GEMINI_API_KEY);

  return Object.freeze({
    nodeEnv,
    isProduction: nodeEnv === 'production',
    isTesting: nodeEnv === 'testing',
    host,
    port,
    corsOriginsRaw,
    geminiApiKey,
    hasGeminiApiKey: geminiApiKey !== undefined,
  });
}

/**
 * Return missing or insecure configuration variable names without ever
 * exposing environment values.
 */
export function auditServerEnv(config: ServerEnvConfig): readonly string[] {
  const issues: string[] = [];
  if (config.isProduction && !config.corsOriginsRaw) {
    issues.push('EXPRESS_CORS_ORIGINS is unset in production (cross-origin requests denied).');
  }
  if (!config.hasGeminiApiKey) {
    issues.push('GEMINI_API_KEY is unset (server-side AI endpoints will fail safely until configured).');
  }
  return issues;
}
