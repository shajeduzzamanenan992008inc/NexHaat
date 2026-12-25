/**
 * Faithful TypeScript / Canvas2D port of the Python NexHaat core avatar:
 *  - app/ai/core/avatar_raster.py  (CAM_D=4.6 perspective-correct z-buffer rasterizer)
 *  - app/ai/core/avatar_render.py  (matcap studio lighting, Fresnel, seam grooves,
 *                                   scan sweep, lamp bounce, almond iris eyes,
 *                                   lip-polygon speaking mouth, 1/4-res box bloom,
 *                                   cached static bust layer, silhouette edge AA)
 *  - app/ai/core/avatar.py         (HoloAvatar animation rig: integrated sway,
 *                                   exponential mouth timing, brow lift, state gaze
 *                                   bias, deliberate glance, natural blink, auto scale)
 *  - app/ai/core/viseme.py         (text -> viseme schedule for lip-sync articulation)
 */

import { HOLO_AVATAR_MESH, type HoloAvatarMeshData } from '../data/holoAvatarMesh';

export type HoloAvatarState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'paused';
export type RGB = [number, number, number];

export interface VisemeFrame {
  open: number;
  wide: number;
  closure: number;
  level: number;
}

const CAM_D = 4.6;
const VIEW_W = 3.2;
const VIEW_H = 4.2;
const HEAD_UP = 1.15;
const GLOW_DOWN = 4;
const TEX_RES = 96;
const MATCAP_SIZE = 128;

// Exact timing constants from app/ai/core/avatar.py
const TAU_OPEN = 0.022;
const TAU_SHUT = 0.012;
const TAU_REST = 0.055;
const TAU_SHAPE = 0.018;
const MIC_FLOOR = 0.14;
const CLOSE_FRAC = 0.1;

// Exact eye constants from app/ai/core/avatar_render.py
const EYE_A = 0.168;
const EYE_UP = 0.096;
const EYE_LO = 0.064;
const EYE_TILT = 0.15;
const IRIS = 0.088;

const LEVEL_SCALE = [0.36, 0.48, 0.62, 0.78] as const;

// Viseme table from app/ai/core/viseme.py
const VISEMES: Record<string, [number, number, number]> = {
  REST: [0.0, 0.0, 0.0],
  AA: [0.92, -0.05, 0.0],
  E: [0.52, 0.42, 0.0],
  I: [0.2, 0.62, 0.0],
  O: [0.55, -0.52, 0.0],
  U: [0.26, -0.74, 0.0],
  MBP: [0.0, 0.0, 1.0],
  FV: [0.1, 0.22, 0.55],
  S: [0.16, 0.42, 0.0],
  L: [0.36, 0.18, 0.0],
  TD: [0.28, 0.12, 0.0],
  K: [0.3, -0.04, 0.0],
  R: [0.28, -0.16, 0.0],
};

const VISEME_DUR: Record<string, number> = {
  REST: 1.0,
  AA: 1.15,
  E: 1.05,
  I: 1.0,
  O: 1.1,
  U: 1.05,
  MBP: 0.5,
  FV: 0.8,
  S: 0.9,
  L: 0.65,
  TD: 0.5,
  K: 0.55,
  R: 0.55,
};

const VISEME_LETTER: Record<string, string> = {
  a: 'AA',
  e: 'E',
  i: 'I',
  y: 'I',
  o: 'O',
  u: 'U',
  w: 'U',
  b: 'MBP',
  p: 'MBP',
  m: 'MBP',
  f: 'FV',
  v: 'FV',
  s: 'S',
  z: 'S',
  c: 'S',
  j: 'S',
  x: 'S',
  l: 'L',
  t: 'TD',
  d: 'TD',
  n: 'TD',
  k: 'K',
  g: 'K',
  h: 'K',
  q: 'K',
  r: 'R',
};

const VISEME_DIGRAPH: Record<string, string> = {
  sh: 'S',
  ch: 'S',
  ts: 'S',
  th: 'TD',
  ck: 'K',
  ng: 'K',
  gh: 'K',
  ph: 'FV',
  oo: 'U',
  ou: 'O',
  ow: 'O',
  wh: 'U',
  ee: 'I',
  ea: 'I',
  ie: 'I',
  qu: 'K',
};

/** Generate a 50 Hz (20 ms hop) viseme schedule from spoken text. */
export function buildVisemeSchedule(text: string, durationSec?: number): VisemeFrame[] {
  const clean = text.trim();
  if (!clean) return [];

  const tokens: string[] = [];
  let mapped = 0;
  let totalAlpha = 0;
  const lowered = clean.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  for (let i = 0; i < lowered.length; i++) {
    const ch = lowered[i];
    if (ch === ' ' || ch === '\n' || ch === '\t') {
      tokens.push('REST');
      continue;
    }
    if (ch === '.' || ch === ',' || ch === '!' || ch === '?' || ch === ';' || ch === ':') {
      tokens.push('REST', 'REST');
      continue;
    }
    if (/[a-z]/.test(ch)) {
      totalAlpha++;
      mapped++;
      const two = lowered.slice(i, i + 2);
      if (VISEME_DIGRAPH[two]) {
        tokens.push(VISEME_DIGRAPH[two]);
        i++;
      } else if (VISEME_LETTER[ch]) {
        tokens.push(VISEME_LETTER[ch]);
      }
    } else if (/[^\x00-\x7F]/.test(ch)) {
      totalAlpha++;
    }
  }

  // Non-Latin scripts (e.g. Bengali) fall back gracefully to a natural rhythmic envelope.
  if (totalAlpha === 0 || mapped / totalAlpha < 0.55 || tokens.length === 0) {
    const estSec = durationSec ?? Math.min(8, Math.max(1.6, clean.length * 0.065));
    const nFrames = Math.max(20, Math.round(estSec * 50));
    const out: VisemeFrame[] = [];
    for (let k = 0; k < nFrames; k++) {
      const t = k * 0.02;
      const syll = 0.5 + 0.5 * Math.sin(t * 14.2) * (0.65 + 0.35 * Math.cos(t * 5.7));
      const pause = Math.sin(t * 2.1) > -0.78 ? 1 : 0.06;
      const lv = Math.max(0, Math.min(1, syll * pause));
      out.push({
        open: lv > 0.15 ? 0.25 + 0.65 * lv : 0.0,
        wide: 0.32 * Math.sin(t * 4.3),
        closure: lv < 0.14 ? 0.85 : 0.0,
        level: lv,
      });
    }
    return out;
  }

  const rawFrames: VisemeFrame[] = [];
  for (const sym of tokens) {
    const [op, wd, cl] = VISEMES[sym] ?? VISEMES.REST;
    const durUnits = VISEME_DUR[sym] ?? 0.6;
    const frames = Math.max(1, Math.round(durUnits * 3.4));
    for (let j = 0; j < frames; j++) {
      const p = frames > 1 ? j / (frames - 1) : 0.5;
      const env = sym === 'REST' ? 0 : Math.sin(Math.PI * Math.min(1, Math.max(0, p)));
      const level = sym === 'REST' || cl >= 0.9 ? 0.04 : 0.28 + 0.72 * env;
      rawFrames.push({
        open: cl >= 0.9 ? 0 : op,
        wide: wd,
        closure: cl,
        level,
      });
    }
  }

  if (durationSec && durationSec > 0 && rawFrames.length > 0) {
    const targetLen = Math.max(16, Math.round(durationSec * 50));
    const resampled: VisemeFrame[] = new Array(targetLen);
    for (let i = 0; i < targetLen; i++) {
      const src = Math.min(rawFrames.length - 1, Math.floor((i / targetLen) * rawFrames.length));
      resampled[i] = rawFrames[src];
    }
    return resampled;
  }

  return rawFrames;
}

function rate(dt: number, tau: number): number {
  return 1 - Math.exp(-dt / tau);
}

function ss(e0: number, e1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
  return t * t * (3 - 2 * t);
}

function mix(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function tonemapChannel(c: number): number {
  const s = c / (1 + 0.18 * c);
  const clamped = s < 0 ? 0 : s > 1 ? 1 : s;
  return Math.sqrt(clamped);
}

interface EnvLight {
  dx: number;
  dy: number;
  dz: number;
  r: number;
  g: number;
  b: number;
  inten: number;
  ci: number;
  co: number;
}

function makeEnvLights(primary: RGB): EnvLight[] {
  const rimR = 0.35 + 0.65 * primary[0];
  const rimG = 0.35 + 0.65 * primary[1];
  const rimB = 0.35 + 0.65 * primary[2];
  const raw: Array<[[number, number, number], RGB, number, number, number]> = [
    [[-0.52, 0.6, 0.6], [0.9, 0.95, 1.0], 4.2, 0.975, 0.86],
    [[0.04, 0.97, 0.24], [0.8, 0.9, 1.0], 2.4, 0.965, 0.8],
    [[0.8, 0.14, 0.58], [0.6, 0.74, 1.0], 0.55, 0.95, 0.7],
    [[-0.3, 0.52, 0.8], [1.0, 1.0, 1.0], 7.0, 0.999, 0.993],
    [[0.34, 0.42, 0.84], [0.85, 0.92, 1.0], 4.0, 0.9985, 0.992],
    [[-0.92, 0.22, -0.3], [rimR, rimG, rimB], 1.1, 0.975, 0.86],
    [[0.92, 0.22, -0.3], [rimR, rimG, rimB], 1.1, 0.975, 0.86],
    [[0.0, -0.55, 0.83], [0.8, 0.78, 0.76], 0.35, 0.92, 0.55],
  ];
  return raw.map(([d, c, inten, ci, co]) => {
    const ln = Math.hypot(d[0], d[1], d[2]) || 1;
    return {
      dx: d[0] / ln,
      dy: d[1] / ln,
      dz: d[2] / ln,
      r: c[0],
      g: c[1],
      b: c[2],
      inten,
      ci,
      co,
    };
  });
}

function boxBlurRGB(src: Float32Array, w: number, h: number, k: number): Float32Array {
  const tmp = new Float32Array(w * h * 3);
  const out = new Float32Array(w * h * 3);
  const inv = 1 / (2 * k + 1);

  // Horizontal pass
  for (let y = 0; y < h; y++) {
    const row = y * w;
    for (let x = 0; x < w; x++) {
      let sr = 0;
      let sg = 0;
      let sb = 0;
      for (let d = -k; d <= k; d++) {
        const xx = x + d < 0 ? 0 : x + d >= w ? w - 1 : x + d;
        const i = (row + xx) * 3;
        sr += src[i];
        sg += src[i + 1];
        sb += src[i + 2];
      }
      const o = (row + x) * 3;
      tmp[o] = sr * inv;
      tmp[o + 1] = sg * inv;
      tmp[o + 2] = sb * inv;
    }
  }

  // Vertical pass
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      let sr = 0;
      let sg = 0;
      let sb = 0;
      for (let d = -k; d <= k; d++) {
        const yy = y + d < 0 ? 0 : y + d >= h ? h - 1 : y + d;
        const i = (yy * w + x) * 3;
        sr += tmp[i];
        sg += tmp[i + 1];
        sb += tmp[i + 2];
      }
      const o = (y * w + x) * 3;
      out[o] = sr * inv;
      out[o + 1] = sg * inv;
      out[o + 2] = sb * inv;
    }
  }
  return out;
}

/** Bake [mirror spec (0..2), satin rough spec (3..5), diffuse (6..8)] matcap table. */
function makeMatcaps(primary: RGB, size = MATCAP_SIZE): Float32Array {
  const lights = makeEnvLights(primary);
  const spec = new Float32Array(size * size * 3);
  const dif = new Float32Array(size * size * 3);

  for (let y = 0; y < size; y++) {
    const ny0 = -((y + 0.5) / size * 2 - 1);
    for (let x = 0; x < size; x++) {
      const nx0 = (x + 0.5) / size * 2 - 1;
      const r2 = Math.min(nx0 * nx0 + ny0 * ny0, 0.9999);
      const nz0 = Math.sqrt(1 - r2);
      const invLen = 1 / (Math.hypot(nx0, ny0, nz0) || 1);
      const nx = nx0 * invLen;
      const ny = ny0 * invLen;
      const nz = nz0 * invLen;

      // Reflected ray for view (0, 0, 1)
      const rfx = 2 * nz * nx;
      const rfy = 2 * nz * ny;
      const rfz = 2 * nz * nz - 1;

      const t1 = ss(-1.0, 0.1, rfy);
      const t2 = ss(0.05, 1.0, rfy);
      const hz = 1 - 0.55 * Math.exp(-((rfy / 0.16) ** 2));
      let sr = mix(mix(0.008, 0.024, t1), 0.13, t2) * hz;
      let sg = mix(mix(0.01, 0.038, t1), 0.185, t2) * hz;
      let sb = mix(mix(0.016, 0.072, t1), 0.29, t2) * hz;

      const skyT = ny * 0.5 + 0.5;
      let dr = mix(0.012, 0.075, skyT);
      let dg = mix(0.015, 0.095, skyT);
      let db = mix(0.022, 0.13, skyT);

      for (let li = 0; li < lights.length; li++) {
        const L = lights[li];
        const dd = rfx * L.dx + rfy * L.dy + rfz * L.dz;
        const sw = ss(L.co, L.ci, dd) * L.inten;
        sr += L.r * sw;
        sg += L.g * sw;
        sb += L.b * sw;

        const ndl = nx * L.dx + ny * L.dy + nz * L.dz;
        if (ndl > 0) {
          const dw = 0.55 * L.inten * (1 - L.co) * ndl;
          dr += L.r * dw;
          dg += L.g * dw;
          db += L.b * dw;
        }
      }

      const idx = (y * size + x) * 3;
      spec[idx] = sr;
      spec[idx + 1] = sg;
      spec[idx + 2] = sb;
      dif[idx] = dr;
      dif[idx + 1] = dg;
      dif[idx + 2] = db;
    }
  }

  const rough = boxBlurRGB(boxBlurRGB(spec, size, size, 6), size, size, 6);
  const packed = new Float32Array(size * size * 9);
  for (let i = 0; i < size * size; i++) {
    const s = i * 3;
    const d = i * 9;
    packed[d] = spec[s];
    packed[d + 1] = spec[s + 1];
    packed[d + 2] = spec[s + 2];
    packed[d + 3] = rough[s];
    packed[d + 4] = rough[s + 1];
    packed[d + 5] = rough[s + 2];
    packed[d + 6] = dif[s];
    packed[d + 7] = dif[s + 1];
    packed[d + 8] = dif[s + 2];
  }
  return packed;
}

/** Bake material LUT: (tone, groove, glow, core) over head-local (x, y) in [-1, 1]. */
function buildMaterialTexture(res = TEX_RES): Float32Array {
  const tex = new Float32Array(res * res * 4);
  for (let yi = 0; yi < res; yi++) {
    const v = 1 - (2 * yi) / (res - 1);
    for (let xi = 0; xi < res; xi++) {
      const u = -1 + (2 * xi) / (res - 1);
      const face = Math.exp(-((u / 0.55) ** 2 + ((v + 0.05) / 0.75) ** 2));
      const tone = Math.max(0, Math.min(1, 0.34 + 0.46 * face + 0.06 * Math.cos(u * 7.0)));
      const g1 = 0.85 * Math.exp(-(((Math.abs(u) - 0.52) / 0.035) ** 2));
      const g2 = 0.6 * Math.exp(-(((v + 0.62) / 0.03) ** 2));
      const groove = Math.max(0, Math.min(1, Math.max(g1, g2)));
      const core = Math.max(
        0,
        Math.min(
          1,
          0.55 *
            Math.exp(-(((Math.abs(u) - 0.3) / 0.02) ** 2)) *
            Math.exp(-(((v - 0.3) / 0.35) ** 2)),
        ),
      );
      const idx = (yi * res + xi) * 4;
      tex[idx] = tone;
      tex[idx + 1] = groove;
      tex[idx + 2] = 0;
      tex[idx + 3] = core;
    }
  }
  return tex;
}

interface StaticCache {
  key: string;
  body: Uint8ClampedArray;
  zc: Float32Array;
  glow: Float32Array | null;
  gw: number;
  gh: number;
}

export class HoloAvatarEngine {
  readonly mesh: HoloAvatarMeshData;
  private readonly v0: Float32Array;
  private readonly n0: Float32Array;
  private readonly ao: Float32Array;
  private readonly jawW: Float32Array;
  private readonly browW: Float32Array;
  private readonly lipsW: Float32Array;
  private readonly faces: Int32Array;
  private readonly wireEdges: Int32Array;
  private readonly bustV: Float32Array;
  private readonly bustN: Float32Array;
  private readonly bustFaces: Int32Array;
  private readonly tex: Float32Array;

  // Dynamic pose buffers
  private readonly P: Float32Array;
  private readonly N: Float32Array;
  private readonly xs: Float32Array;
  private readonly ys: Float32Array;
  private readonly iw: Float32Array;

  // Offscreen canvas / image buffers
  private workCanvas: HTMLCanvasElement;
  private workCtx: CanvasRenderingContext2D;
  private glowCanvas: HTMLCanvasElement;
  private glowCtx: CanvasRenderingContext2D;
  private frameImg: ImageData | null = null;
  private glowImg: ImageData | null = null;
  private zBuf = new Float32Array(0);
  private triBuf = new Int32Array(0);
  private b0Buf = new Float32Array(0);
  private b1Buf = new Float32Array(0);
  private b2Buf = new Float32Array(0);
  private emitBuf = new Float32Array(0);
  private edgeMask = new Uint8Array(0);
  private edgeNb = new Uint8Array(0);

  // Cached matcap + static bust
  private matcap: Float32Array | null = null;
  private matcapKey = '';
  private staticCache: StaticCache | null = null;

  // Animation state (from app/ai/core/avatar.py HoloAvatar)
  private t = 0;
  private sway = 0;
  private yaw = 0;
  private pitch = 0;
  private mouth = 0;
  private glow = 0;
  private scan = -1.6;
  private blink = 0;
  private blinkAt = 2.8;
  private ampSlow = 0;
  private expr = 0;
  private exprTgt = 0;
  private exprAt = 0;
  private brow = 0;
  private emph = 0;
  private gazeX = 0;
  private gazeY = 0;
  private gazeTgtX = 0;
  private gazeTgtY = 0;
  private gazeAt = 0;
  private gazeBiasX = 0;
  private gazeBiasY = 0;
  private biasTgtX = 0;
  private biasTgtY = 0;
  private biasAt = 0;
  private lids = 1;
  private browBias = 0;
  private glanceState: { dx: number; dy: number; until: number } | null = null;
  private vOpen = 1;
  private vWide = 0;
  private wide = 0;
  private vPeak = 0.18;

  private level = 2;
  private readonly tail: number;

  constructor(mesh: HoloAvatarMeshData = HOLO_AVATAR_MESH) {
    this.mesh = mesh;
    this.v0 = new Float32Array(mesh.v0);
    this.n0 = new Float32Array(mesh.n0);
    this.ao = new Float32Array(mesh.ao);
    this.jawW = new Float32Array(mesh.jaw);
    this.browW = new Float32Array(mesh.brow);
    this.lipsW = new Float32Array(mesh.lips);
    this.faces = new Int32Array(mesh.faces);
    this.wireEdges = new Int32Array(mesh.wireEdges);
    this.bustV = new Float32Array(mesh.bustV);
    this.bustN = new Float32Array(mesh.bustN);
    this.bustFaces = new Int32Array(mesh.bustFaces);
    this.tex = buildMaterialTexture(TEX_RES);

    this.P = new Float32Array(mesh.nHead * 3);
    this.N = new Float32Array(mesh.nHead * 3);
    this.xs = new Float32Array(mesh.nHead);
    this.ys = new Float32Array(mesh.nHead);
    this.iw = new Float32Array(mesh.nHead);
    this.tail = mesh.nUp + mesh.nLo;

    this.workCanvas = document.createElement('canvas');
    const wctx = this.workCanvas.getContext('2d');
    if (!wctx) throw new Error('Could not initialize 2D context for HoloAvatar.');
    this.workCtx = wctx;

    this.glowCanvas = document.createElement('canvas');
    const gctx = this.glowCanvas.getContext('2d');
    if (!gctx) throw new Error('Could not initialize glow context for HoloAvatar.');
    this.glowCtx = gctx;
  }

  private ensureBuffers(W: number, H: number): void {
    const n = W * H;
    if (this.zBuf.length !== n) {
      this.zBuf = new Float32Array(n);
      this.triBuf = new Int32Array(n);
      this.b0Buf = new Float32Array(n);
      this.b1Buf = new Float32Array(n);
      this.b2Buf = new Float32Array(n);
      this.emitBuf = new Float32Array(n * 3);
      this.edgeMask = new Uint8Array(n);
      this.edgeNb = new Uint8Array(n);
      this.workCanvas.width = W;
      this.workCanvas.height = H;
      this.frameImg = this.workCtx.createImageData(W, H);
    }
    const gw = Math.max(4, Math.floor(W / GLOW_DOWN));
    const gh = Math.max(4, Math.floor(H / GLOW_DOWN));
    if (this.glowCanvas.width !== gw || this.glowCanvas.height !== gh) {
      this.glowCanvas.width = gw;
      this.glowCanvas.height = gh;
      this.glowImg = this.glowCtx.createImageData(gw, gh);
    }
  }

  glance(dx: number, dy: number, hold = 1.1): void {
    this.glanceState = {
      dx: Math.max(-1, Math.min(1, dx)),
      dy: Math.max(-1, Math.min(1, dy)),
      until: this.t + Math.max(0.1, hold),
    };
  }

  private mouthStep(
    dt: number,
    amp: number,
    live: boolean,
    vOpen: number | null,
    vLevel: number | null,
  ): void {
    let shape = 1.0;
    if (vOpen !== null) {
      this.vOpen += (vOpen - this.vOpen) * rate(dt, TAU_SHAPE);
      shape = this.vOpen;
    }
    let drive: number;
    if (vLevel === null) {
      const gated = Math.max(0, (amp - MIC_FLOOR) / (1 - MIC_FLOOR));
      drive = gated ** 0.6 * shape ** 0.75;
    } else {
      this.vPeak = Math.max(vLevel, this.vPeak - dt * 0.55);
      const ref = Math.max(0.18, this.vPeak);
      const q = (vLevel - CLOSE_FRAC * ref) / (ref * (1 - CLOSE_FRAC));
      drive = Math.max(0, Math.min(1, q)) ** 0.85 * shape ** 0.75;
    }
    const target = live ? Math.min(1, drive) : 0;
    const tau = target > this.mouth ? TAU_OPEN : live ? TAU_SHUT : TAU_REST;
    this.mouth += (target - this.mouth) * rate(dt, tau);
    if (this.mouth < 0.002) this.mouth = 0;
  }

  step(opts: {
    dt: number;
    amp: number;
    state: HoloAvatarState;
    pointerX?: number;
    pointerY?: number;
    viseme?: VisemeFrame | null;
    paused?: boolean;
  }): void {
    const dt = Math.max(0.001, Math.min(0.1, opts.dt));
    const amp = Math.max(0, Math.min(1, opts.amp));
    const paused = Boolean(opts.paused || opts.state === 'paused');
    const live = opts.state === 'speaking' && !paused;
    const thinking = opts.state === 'thinking';
    const listening = opts.state === 'listening';

    this.t += dt;
    const t = this.t;

    const speed = (paused ? 0.35 : 1.0) * (live ? 1.25 : 1.0);
    this.sway += dt * speed;
    const s = this.sway;
    this.yaw = 0.24 * Math.sin(s * 0.31) + 0.08 * Math.sin(s * 0.73 + 1.3);
    this.pitch = 0.055 * Math.sin(s * 0.23 + 0.7) + 0.022 * Math.sin(s * 0.61);

    // Gentle gaze follow from user pointer
    if (typeof opts.pointerX === 'number' && typeof opts.pointerY === 'number') {
      this.yaw += opts.pointerX * 0.24;
      this.pitch -= opts.pointerY * 0.14;
    }

    const v = opts.viseme ?? null;
    this.mouthStep(dt, amp, live, v ? v.open : null, v ? v.level : null);

    // Syllable emphasis nod
    this.emph += (this.mouth - this.emph) * rate(dt, this.mouth > this.emph ? 0.055 : 0.32);
    this.pitch -= this.emph * 0.028;
    this.yaw += 0.018 * Math.sin(t * 1.7) * this.emph;

    // Brow lift follows phrase envelope
    const env = live ? amp : 0;
    this.ampSlow += (env - this.ampSlow) * rate(dt, env > this.ampSlow ? 0.16 : 0.36);
    if (live) {
      if (t >= this.exprAt) {
        this.exprTgt = -0.35 + Math.random() * 1.35;
        this.exprAt = t + 1.1 + Math.random() * 2.0;
      }
    } else {
      this.exprTgt = 0;
      this.exprAt = t + 0.8;
    }
    this.expr += (this.exprTgt - this.expr) * 0.075;
    const browT = Math.max(-0.4, Math.min(1.2, 0.55 * this.ampSlow + 0.6 * this.expr + this.browBias));
    this.brow += (browT - this.brow) * 0.2;

    // State-driven expression (gaze bias + lid openness + brow concentration)
    let browBiasTgt = 0;
    let lidTgt = 1;
    if (thinking) {
      if (t >= this.biasAt) {
        this.biasTgtX = (Math.random() < 0.5 ? -1 : 1) * (0.45 + Math.random() * 0.35);
        this.biasTgtY = 0.25 + Math.random() * 0.3;
        this.biasAt = t + 1.4 + Math.random() * 1.6;
      }
      browBiasTgt = -0.28;
      lidTgt = 0.94;
    } else if (paused) {
      this.biasTgtX = 0;
      this.biasTgtY = -0.2;
      browBiasTgt = -0.06;
      lidTgt = 0.32;
    } else {
      this.biasTgtX = 0;
      this.biasTgtY = 0;
      this.biasAt = 0;
      browBiasTgt = listening ? 0.12 : 0;
      lidTgt = 1.0;
    }
    this.gazeBiasX += (this.biasTgtX - this.gazeBiasX) * 0.06;
    this.gazeBiasY += (this.biasTgtY - this.gazeBiasY) * 0.06;
    this.lids += (lidTgt - this.lids) * 0.08;
    this.browBias += (browBiasTgt - this.browBias) * 0.06;

    // Saccades
    if (t >= this.gazeAt) {
      const reach = live ? 0.85 : thinking ? 0.35 : 0.45;
      this.gazeTgtX = (Math.random() * 2 - 1) * reach;
      this.gazeTgtY = (Math.random() * 2 - 1) * reach * 0.55;
      this.gazeAt = t + (live ? 0.55 + Math.random() * 1.7 : thinking ? 1.8 + Math.random() * 2.4 : 1.3 + Math.random() * 2.8);
    }
    let tgtGX = this.gazeTgtX;
    let tgtGY = this.gazeTgtY;
    if (typeof opts.pointerX === 'number' && typeof opts.pointerY === 'number' && !thinking && !paused) {
      tgtGX = tgtGX * 0.35 + opts.pointerX * 0.72;
      tgtGY = tgtGY * 0.35 - opts.pointerY * 0.58;
    }
    if (this.glanceState) {
      if (t < this.glanceState.until) {
        tgtGX = this.glanceState.dx;
        tgtGY = this.glanceState.dy;
      } else {
        this.glanceState = null;
      }
    }
    this.gazeX += (Math.max(-1, Math.min(1, tgtGX + this.gazeBiasX)) - this.gazeX) * 0.3;
    this.gazeY += (Math.max(-1, Math.min(1, tgtGY + this.gazeBiasY)) - this.gazeY) * 0.3;

    // Lip spread/round
    const wideT = live && v ? v.wide : 0;
    this.vWide = wideT;
    this.wide += (Math.max(-1, Math.min(1, this.vWide)) - this.wide) * rate(dt, 0.03);

    const glowTarget = paused ? 0 : amp;
    this.glow += (glowTarget - this.glow) * (glowTarget > this.glow ? 0.35 : 0.1);
    this.scan += dt * (0.55 + 1.5 * this.glow);
    if (this.scan > 1.35) this.scan = -1.75;

    // Natural blinking (suppressed while paused or concentrated)
    if (this.blink > 0) {
      this.blink = Math.max(0, this.blink - dt * 8.5);
    } else if (t >= this.blinkAt) {
      if (paused) {
        this.blinkAt = t + 6.0;
      } else {
        this.blink = 1.0;
        const gap = thinking ? 5.5 : 3.4;
        this.blinkAt = t + gap + Math.random() * 3.1;
      }
    }
  }

  private ensureMatcap(primary: RGB): void {
    const key = `${primary[0].toFixed(3)},${primary[1].toFixed(3)},${primary[2].toFixed(3)}`;
    if (!this.matcap || this.matcapKey !== key) {
      this.matcap = makeMatcaps(primary, MATCAP_SIZE);
      this.matcapKey = key;
      this.staticCache = null;
    }
  }

  private poseMesh(): void {
    const { nHead, nBase, browLift, jawPivot, jawMax, lipCentre, upIdx, loIdx, eyeLIdx, eyeRIdx } = this.mesh;
    this.P.set(this.v0);
    this.N.set(this.n0);

    const brow = this.brow;
    const mouth = this.mouth;
    const wide = this.wide;
    const doBrow = Math.abs(brow) > 0.004;
    const doLips = Math.abs(wide) > 0.01 && mouth > 0;
    const doJaw = mouth > 0.004;

    for (let i = 0; i < nBase; i++) {
      const o = i * 3;
      let px = this.P[o];
      let py = this.P[o + 1];
      let pz = this.P[o + 2];

      if (doBrow) {
        py += this.browW[i] * brow * browLift;
      }
      if (doLips) {
        const k = this.lipsW[i] * wide * mouth;
        px += k * (px - lipCentre[0]) * 0.55;
        py += k * (py - lipCentre[1]) * 0.3;
        pz -= k * 0.055;
      }
      if (doJaw) {
        const ang = this.jawW[i] * Math.min(1, Math.max(0, mouth)) * jawMax;
        if (ang > 0) {
          const ca = Math.cos(ang);
          const sa = Math.sin(ang);
          const dy = py - jawPivot[1];
          const dz = pz - jawPivot[2];
          py = jawPivot[1] + dy * ca - dz * sa;
          pz = jawPivot[2] + dy * sa + dz * ca;
        }
      }
      this.P[o] = px;
      this.P[o + 1] = py;
      this.P[o + 2] = pz;
    }

    const cy = Math.cos(this.yaw);
    const sy = Math.sin(this.yaw);
    const cp = Math.cos(this.pitch);
    const sp = Math.sin(this.pitch);
    const r00 = cy;
    const r02 = sy;
    const r10 = sp * sy;
    const r11 = cp;
    const r12 = -sp * cy;
    const r20 = -cp * sy;
    const r21 = sp;
    const r22 = cp * cy;

    for (let i = 0; i < nHead; i++) {
      const o = i * 3;
      const x = this.P[o];
      const y = this.P[o + 1];
      const z = this.P[o + 2];
      this.P[o] = r00 * x + r02 * z;
      this.P[o + 1] = r10 * x + r11 * y + r12 * z;
      this.P[o + 2] = r20 * x + r21 * y + r22 * z;

      const nx = this.N[o];
      const ny = this.N[o + 1];
      const nz = this.N[o + 2];
      this.N[o] = r00 * nx + r02 * nz;
      this.N[o + 1] = r10 * nx + r11 * ny + r12 * nz;
      this.N[o + 2] = r20 * nx + r21 * ny + r22 * nz;
    }

    // Re-sync appended reference vertices (upper lip arc, lower lip arc, eyes, collar lamp)
    const upStart = nHead - (this.tail + 3);
    for (let i = 0; i < upIdx.length; i++) {
      const dst = (upStart + i) * 3;
      const src = upIdx[i] * 3;
      this.P[dst] = this.P[src];
      this.P[dst + 1] = this.P[src + 1];
      this.P[dst + 2] = this.P[src + 2];
    }
    const loStart = nHead - (this.mesh.nLo + 3);
    for (let i = 0; i < loIdx.length; i++) {
      const dst = (loStart + i) * 3;
      const src = loIdx[i] * 3;
      this.P[dst] = this.P[src];
      this.P[dst + 1] = this.P[src + 1];
      this.P[dst + 2] = this.P[src + 2];
    }

    const writeMean = (dstIdx: number, idxs: number[]) => {
      let mx = 0;
      let my = 0;
      let mz = 0;
      for (const k of idxs) {
        mx += this.P[k * 3];
        my += this.P[k * 3 + 1];
        mz += this.P[k * 3 + 2];
      }
      const inv = 1 / idxs.length;
      const dst = dstIdx * 3;
      this.P[dst] = mx * inv;
      this.P[dst + 1] = my * inv;
      this.P[dst + 2] = mz * inv;
    };
    writeMean(nHead - 3, eyeLIdx);
    writeMean(nHead - 2, eyeRIdx);
    // Collar lamp remains fixed on the static bust
    const lampDst = (nHead - 1) * 3;
    this.P[lampDst] = this.v0[lampDst];
    this.P[lampDst + 1] = this.v0[lampDst + 1];
    this.P[lampDst + 2] = this.v0[lampDst + 2];
  }

  private projectVertices(
    verts: Float32Array,
    count: number,
    outX: Float32Array,
    outY: Float32Array,
    outIw: Float32Array,
    cx: number,
    cy: number,
    r: number,
  ): void {
    for (let i = 0; i < count; i++) {
      const o = i * 3;
      const w = Math.max(0.35, CAM_D - verts[o + 2]);
      const k = (CAM_D / w) * r;
      outX[i] = cx + verts[o] * k;
      outY[i] = cy - verts[o + 1] * k;
      outIw[i] = 1 / w;
    }
  }

  private rasterizeMesh(
    xs: Float32Array,
    ys: Float32Array,
    iw: Float32Array,
    faces: Int32Array,
    W: number,
    H: number,
    zcache: Float32Array | null,
  ): void {
    const n = W * H;
    this.zBuf.fill(0, 0, n);
    this.triBuf.fill(-1, 0, n);

    const nTris = faces.length / 3;
    for (let t = 0; t < nTris; t++) {
      const fo = t * 3;
      const f0 = faces[fo];
      const f1 = faces[fo + 1];
      const f2 = faces[fo + 2];
      const x0 = xs[f0];
      const y0 = ys[f0];
      const x1 = xs[f1];
      const y1 = ys[f1];
      const x2 = xs[f2];
      const y2 = ys[f2];

      const det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
      if (det >= -0.02) continue; // backface + subpixel cull

      const ix0 = Math.max(0, Math.ceil(Math.min(x0, x1, x2)));
      const ix1 = Math.min(W - 1, Math.floor(Math.max(x0, x1, x2)));
      const iy0 = Math.max(0, Math.ceil(Math.min(y0, y1, y2)));
      const iy1 = Math.min(H - 1, Math.floor(Math.max(y0, y1, y2)));
      if (ix1 < ix0 || iy1 < iy0) continue;

      const invDet = 1 / det;
      const a0 = (y1 - y2) * invDet;
      const c0 = (x2 - x1) * invDet;
      const a1 = (y2 - y0) * invDet;
      const c1 = (x0 - x2) * invDet;
      const iwa = iw[f0];
      const iwb = iw[f1];
      const iwc = iw[f2];

      for (let py = iy0; py <= iy1; py++) {
        const dy = py - y2;
        let l0 = a0 * (ix0 - x2) + c0 * dy;
        let l1 = a1 * (ix0 - x2) + c1 * dy;
        const rowOff = py * W;
        for (let px = ix0; px <= ix1; px++) {
          const l2 = 1 - l0 - l1;
          if (l0 >= -1e-4 && l1 >= -1e-4 && l2 >= -1e-4) {
            const z = l0 * iwa + l1 * iwb + l2 * iwc;
            const pidx = rowOff + px;
            if (z > this.zBuf[pidx] && (!zcache || z > zcache[pidx])) {
              this.zBuf[pidx] = z;
              this.triBuf[pidx] = t;
              const wa = l0 * iwa;
              const wb = l1 * iwb;
              const wc = l2 * iwc;
              const tot = wa + wb + wc || 1e-12;
              const invT = 1 / tot;
              this.b0Buf[pidx] = wa * invT;
              this.b1Buf[pidx] = wb * invT;
              this.b2Buf[pidx] = wc * invT;
            }
          }
          l0 += a0;
          l1 += a1;
        }
      }
    }
  }

  private sampleMatcap(nx: number, ny: number, outOffset: number, mc: Float32Array): void {
    const S = MATCAP_SIZE;
    const fx = Math.max(0, Math.min(S - 1.001, (nx * 0.5 + 0.5) * (S - 1)));
    const fy = Math.max(0, Math.min(S - 1.001, (0.5 - ny * 0.5) * (S - 1)));
    const ix = fx | 0;
    const iy = fy | 0;
    const tx = fx - ix;
    const ty = fy - iy;
    const i00 = (iy * S + ix) * 9;
    const i10 = i00 + 9;
    const i01 = i00 + S * 9;
    const i11 = i01 + 9;
    const o = outOffset;
    const c = mc[i00 + o];
    const top = c + (mc[i10 + o] - c) * tx;
    const b0 = mc[i01 + o];
    const bot = b0 + (mc[i11 + o] - b0) * tx;
    this.tmpSample = top + (bot - top) * ty;
  }
  private tmpSample = 0;

  private sampleTex(u: number, v: number): [number, number, number, number] {
    const S = TEX_RES;
    const scale = S / 2;
    const fx = Math.max(0, Math.min(S - 1, Math.round((u + 1) * scale)));
    const fy = Math.max(0, Math.min(S - 1, Math.round((1 - v) * scale)));
    const idx = (fy * S + fx) * 4;
    return [this.tex[idx], this.tex[idx + 1], this.tex[idx + 2], this.tex[idx + 3]];
  }

  private shadeInto(
    body: Uint8ClampedArray,
    W: number,
    H: number,
    cx: number,
    cy: number,
    r: number,
    curN: Float32Array,
    restV: Float32Array,
    restN: Float32Array,
    aoArr: Float32Array | null,
    faces: Int32Array,
    primary: RGB,
    accent: RGB,
    dynamic: boolean,
  ): void {
    const mc = this.matcap!;
    const pulse = 0.78 + 0.45 * this.glow;
    const nPix = W * H;
    this.emitBuf.fill(0, 0, nPix * 3);

    // Precompute bounce lamps (identical to avatar_render.py _lights)
    const lights: Array<{ x: number; y: number; z: number; sx: number; sy: number; rp: number; str: number; rad: number; invRadSq: number; invFade: number }> = [];
    const pushLight = (lx: number, ly: number, lz: number, str: number, rad: number) => {
      const k = CAM_D / (CAM_D - lz);
      lights.push({
        x: lx,
        y: ly,
        z: lz,
        sx: lx * k * r + cx,
        sy: cy - ly * k * r,
        rp: rad * r * 1.25,
        str,
        rad,
        invRadSq: 1 / (rad * rad * 0.18),
        invFade: 1 / (rad * 0.85),
      });
    };

    if (dynamic) {
      const eL = (this.mesh.nHead - 3) * 3;
      const eR = (this.mesh.nHead - 2) * 3;
      const lm = (this.mesh.nHead - 1) * 3;
      pushLight(this.P[eL], this.P[eL + 1], this.P[eL + 2], 0.95, 0.78);
      pushLight(this.P[eR], this.P[eR + 1], this.P[eR + 2], 0.95, 0.78);
      pushLight(this.P[lm], this.P[lm + 1], this.P[lm + 2], 0.5, 0.6);
    } else {
      pushLight(0, -2.16, 0.3, 0.95, 0.95);
      pushLight(-0.62, -1.95, 0.3, 0.6, 0.7);
      pushLight(0.62, -1.95, 0.3, 0.6, 0.7);
    }

    // Eye screen bounds for dynamic pass
    const eyeOpenK = Math.max(0, 1 - this.blink) * (0.42 + 0.58 * this.lids);
    const kEye = (CAM_D / (CAM_D - 0.55)) * r;
    const eyeRpx = kEye * 0.26;
    const eLIdx = this.mesh.nHead - 3;
    const eRIdx = this.mesh.nHead - 2;
    const ctEye = Math.cos(EYE_TILT);
    const stEye = Math.sin(EYE_TILT);
    const eyePulse = 0.82 + 0.4 * this.glow;

    // Mouth polygon bounds for dynamic pass
    let mouthPoly: Array<[number, number]> | null = null;
    let mx0 = 0;
    let mx1 = 0;
    let my0 = 0;
    let my1 = 0;
    if (dynamic && this.mouth >= 0.025) {
      const upStart = this.mesh.nHead - (this.tail + 3);
      const loStart = this.mesh.nHead - (this.mesh.nLo + 3);
      mouthPoly = [];
      mx0 = 1e9;
      mx1 = -1e9;
      my0 = 1e9;
      my1 = -1e9;
      for (let i = 0; i < this.mesh.nUp; i++) {
        const px = this.xs[upStart + i];
        const py = this.ys[upStart + i];
        mouthPoly.push([px, py]);
        if (px < mx0) mx0 = px;
        if (px > mx1) mx1 = px;
        if (py < my0) my0 = py;
        if (py > my1) my1 = py;
      }
      for (let i = this.mesh.nLo - 1; i >= 0; i--) {
        const px = this.xs[loStart + i];
        const py = this.ys[loStart + i];
        mouthPoly.push([px, py]);
        if (px < mx0) mx0 = px;
        if (px > mx1) mx1 = px;
        if (py < my0) my0 = py;
        if (py > my1) my1 = py;
      }
      mx0 -= 2;
      mx1 += 2;
      my0 -= 2;
      my1 += 2;
    }

    const invCamDr = 1 / (CAM_D * r);

    for (let pidx = 0; pidx < nPix; pidx++) {
      const t = this.triBuf[pidx];
      if (t < 0) continue;

      const fo = t * 3;
      const a = faces[fo];
      const b = faces[fo + 1];
      const c = faces[fo + 2];
      const b0 = this.b0Buf[pidx];
      const b1 = this.b1Buf[pidx];
      const b2 = this.b2Buf[pidx];

      const a3 = a * 3;
      const b3 = b * 3;
      const c3 = c * 3;

      let nx = curN[a3] * b0 + curN[b3] * b1 + curN[c3] * b2;
      let ny = curN[a3 + 1] * b0 + curN[b3 + 1] * b1 + curN[c3 + 1] * b2;
      let nz = curN[a3 + 2] * b0 + curN[b3 + 2] * b1 + curN[c3 + 2] * b2;
      const nLen = Math.hypot(nx, ny, nz) || 1e-9;
      nx /= nLen;
      ny /= nLen;
      nz /= nLen;

      const p0x = restV[a3] * b0 + restV[b3] * b1 + restV[c3] * b2;
      const p0y = restV[a3 + 1] * b0 + restV[b3 + 1] * b1 + restV[c3 + 1] * b2;
      const p0z = restV[a3 + 2] * b0 + restV[b3 + 2] * b1 + restV[c3 + 2] * b2;

      const n0x = restN[a3] * b0 + restN[b3] * b1 + restN[c3] * b2;
      const n0z = restN[a3 + 2] * b0 + restN[b3 + 2] * b1 + restN[c3 + 2] * b2;
      const ao = aoArr ? aoArr[a] * b0 + aoArr[b] * b1 + aoArr[c] * b2 : 1;

      const px = pidx % W;
      const py = (pidx / W) | 0;
      const w = 1 / this.zBuf[pidx];
      const kx = w * invCamDr;
      const X = (px - cx) * kx;
      const Y = -(py - cy) * kx;
      const Z = CAM_D - w;

      // Triplanar material LUT lookup
      const wf = Math.max(0, Math.min(1.25, n0z + 0.25));
      const wsRaw = Math.max(0, Math.min(1, Math.abs(n0x) - 0.45));
      const ws = wsRaw * Math.sqrt(wsRaw) * 6;
      const [tf, gf, glf, cf] = this.sampleTex(p0x, p0y);
      let tone = tf * wf + 0.4 * 0.004;
      let groove = gf * wf;
      let glowT = glf * wf;
      let coreT = cf * wf;
      let den = wf + 0.004;
      if (ws > 0.01) {
        const [ts, gs, gls, cs] = this.sampleTex(p0z, p0y);
        tone += ts * ws;
        groove += gs * ws;
        glowT += gls * ws;
        coreT += cs * ws;
        den += ws;
      }
      const invD = 1 / den;
      tone *= invD;
      groove *= invD;
      glowT *= invD;
      coreT *= invD;

      // Matcap diffuse + satin/mirror blend + Fresnel
      const gloss = ss(0.3, 0.8, tone);
      this.sampleMatcap(nx, ny, 0, mc);
      const sp0r = this.tmpSample;
      this.sampleMatcap(nx, ny, 1, mc);
      const sp0g = this.tmpSample;
      this.sampleMatcap(nx, ny, 2, mc);
      const sp0b = this.tmpSample;
      this.sampleMatcap(nx, ny, 3, mc);
      const spRr = this.tmpSample;
      this.sampleMatcap(nx, ny, 4, mc);
      const spRg = this.tmpSample;
      this.sampleMatcap(nx, ny, 5, mc);
      const spRb = this.tmpSample;
      this.sampleMatcap(nx, ny, 6, mc);
      const dfr = this.tmpSample;
      this.sampleMatcap(nx, ny, 7, mc);
      const dfg = this.tmpSample;
      this.sampleMatcap(nx, ny, 8, mc);
      const dfb = this.tmpSample;

      const vz = Math.hypot(X, Y, w) || 1;
      const ndv = Math.max(0, Math.min(1, nz * (w / vz) - nx * (X / vz) - ny * (Y / vz)));
      const oneMinus = 1 - ndv;
      const fres = oneMinus * oneMinus * oneMinus * oneMinus;
      const aoc = 0.22 + 0.78 * ao;
      const refl = 0.012 + 0.988 * tone ** 1.35;
      const spW = refl * (0.6 + 0.7 * fres) * aoc;
      const dfW = 0.34 * tone * aoc;
      const gFactor = 1 - 0.96 * groove;

      let cr = (dfr * dfW + (spRr + (sp0r - spRr) * gloss) * spW) * 0.93 * gFactor;
      let cg = (dfg * dfW + (spRg + (sp0g - spRg) * gloss) * spW) * 1.0 * gFactor;
      let cb = (dfb * dfW + (spRb + (sp0b - spRb) * gloss) * spW) * 1.1 * gFactor;

      if (dynamic && this.scan > -5.0) {
        const band = Math.exp(-(((Y - this.scan) / 0.1) ** 2)) * (0.14 * (0.65 + this.glow)) * tone;
        cr += (primary[0] * 0.9 + 0.1) * band;
        cg += (primary[1] * 0.9 + 0.1) * band;
        cb += (primary[2] * 0.9 + 0.1) * band;
      }

      let er = primary[0] * glowT * pulse + 0.85 * coreT * glowT * 0.9 * pulse;
      let eg = primary[1] * glowT * pulse + 1.0 * coreT * glowT * 0.9 * pulse;
      let eb = primary[2] * glowT * pulse + 1.0 * coreT * glowT * 0.9 * pulse;
      cr += er;
      cg += eg;
      cb += eb;

      // Coloured bounce lights from the android's eyes and collar lamp
      for (let li = 0; li < lights.length; li++) {
        const L = lights[li];
        if (px <= L.sx - L.rp || px >= L.sx + L.rp || py <= L.sy - L.rp || py >= L.sy + L.rp) continue;
        const dx = L.x - X;
        const dy = L.y - Y;
        const dz = L.z + 0.06 - Z;
        const d2 = dx * dx + dy * dy + dz * dz + 1e-4;
        const dist = Math.sqrt(d2);
        const ndl = nx * dx + ny * dy + nz * dz;
        if (ndl <= 0) continue;
        const lam = ndl / dist;
        const q = 1 / (1 + d2 * L.invRadSq);
        const fade = Math.max(0, Math.min(1, (L.rad * 1.2 - dist) * L.invFade));
        const kk = L.str * lam * q * q * fade * (0.1 + 0.9 * tone) * aoc;
        cr += kk * (primary[0] + 0.04);
        cg += kk * (primary[1] + 0.04);
        cb += kk * (primary[2] + 0.04);
      }

      // Dynamic anatomical glowing eyes (exact SDF from avatar_render.py _eyes)
      if (dynamic) {
        for (let si = 0; si < 2; si++) {
          const iv = si === 0 ? eLIdx : eRIdx;
          const sgn = si === 0 ? -1 : 1;
          const scx = this.xs[iv];
          const scy = this.ys[iv];
          if (px <= scx - eyeRpx || px >= scx + eyeRpx || py <= scy - eyeRpx * 0.8 || py >= scy + eyeRpx * 0.8) {
            continue;
          }
          const ec = si === 0 ? this.mesh.eyeLc : this.mesh.eyeRc;
          const dx = p0x - ec[0];
          const dy = p0y - ec[1];
          const u = sgn * dx * ctEye + dy * stEye;
          const v = -sgn * dx * stEye + dy * ctEye;
          const un = Math.max(-1, Math.min(1, u / EYE_A));
          const lens = Math.max(0, 1 - un * un);
          const bUp = EYE_UP * eyeOpenK * lens ** 0.78;
          const bLo = EYE_LO * Math.max(eyeOpenK, 0.25) * lens ** 0.9;
          const dIn = v > 0 ? v - bUp : -v - bLo;
          const d = Math.abs(u) > EYE_A ? Math.hypot(Math.abs(u) - EYE_A, v) : dIn;
          const inside = 1 - ss(-0.0035, 0.0035, d);
          const frame = (1 - ss(0, 0.016, d)) * (d > -0.0035 ? 1 : 0);
          const dim = 1 - 0.8 * frame;
          cr *= dim;
          cg *= dim;
          cb *= dim;

          if (inside > 0.005) {
            const cu = this.gazeX * 0.34 * EYE_A * sgn;
            const cv = this.gazeY * 0.4 * EYE_UP;
            const rr = Math.hypot((u - cu) / IRIS, (v - cv) / IRIS);
            const rings = Math.max(0, Math.min(1, 0.5 + 0.9 * Math.cos(rr * Math.PI * 4.4 - this.t * 0.9)));
            const iris = 1 - ss(0.82, 1.0, rr);
            const coreg = Math.exp(-((rr / 0.34) ** 2));
            const lidShade = 1 - 0.5 * ss(0.3, 1.0, Math.max(0, v) / (bUp + 1e-4));
            const pup = Math.exp(-(((rr - 0.56) / 0.05) ** 2));
            const eVal =
              (0.22 + 0.95 * iris * (0.16 + 0.84 * rings)) *
              (1 - 0.55 * pup) *
              lidShade *
              inside *
              eyePulse;
            const cBoost = coreg * inside * 0.8 * eyePulse;
            const ecr = accent[0] * 1.35 * eVal + 0.9 * cBoost;
            const ecg = accent[1] * 1.35 * eVal + 1.0 * cBoost;
            const ecb = accent[2] * 1.35 * eVal + 1.0 * cBoost;
            const keep = 1 - 0.9 * inside;
            cr = cr * keep + ecr;
            cg = cg * keep + ecg;
            cb = cb * keep + ecb;
            er += ecr;
            eg += ecg;
            eb += ecb;
          }
        }

        // Dynamic inner-lip speaking cavity polygon SDF (avatar_render.py _mouth)
        if (mouthPoly && px > mx0 && px < mx1 && py > my0 && py < my1) {
          let inside = false;
          let dmin = 1e9;
          const nP = mouthPoly.length;
          for (let i = 0; i < nP; i++) {
            const pA = mouthPoly[i];
            const pB = mouthPoly[(i + 1) % nP];
            if ((pA[1] > py) !== (pB[1] > py)) {
              const xInt = ((pB[0] - pA[0]) * (py - pA[1])) / (pB[1] - pA[1] + 1e-9) + pA[0];
              if (px < xInt) inside = !inside;
            }
            const ex = pB[0] - pA[0];
            const ey = pB[1] - pA[1];
            const tt = Math.max(0, Math.min(1, ((px - pA[0]) * ex + (py - pA[1]) * ey) / (ex * ex + ey * ey + 1e-9)));
            const dist = Math.hypot(px - (pA[0] + tt * ex), py - (pA[1] + tt * ey));
            if (dist < dmin) dmin = dist;
          }
          const sd = inside ? -dmin : dmin;
          const m = 1 - ss(-0.8, 0.8, sd);
          if (m > 0.01) {
            const yy = Math.max(0, Math.min(1, (py - my0) / Math.max(1, my1 - my0)));
            const glowM = (0.008 + 0.06 * this.mouth) * Math.sin(Math.PI * yy) ** 0.8;
            const cavR = 0.002 + primary[0] * glowM;
            const cavG = 0.002 + primary[1] * glowM;
            const cavB = 0.003 + primary[2] * glowM;
            cr = cr * (1 - m) + cavR * m;
            cg = cg * (1 - m) + cavG * m;
            cb = cb * (1 - m) + cavB * m;
            er += primary[0] * glowM * m * 0.85;
            eg += primary[1] * glowM * m * 0.85;
            eb += primary[2] * glowM * m * 0.85;
          }
        }
      }

      const o4 = pidx * 4;
      body[o4] = (tonemapChannel(cr) * 255 + 0.5) | 0;
      body[o4 + 1] = (tonemapChannel(cg) * 255 + 0.5) | 0;
      body[o4 + 2] = (tonemapChannel(cb) * 255 + 0.5) | 0;
      body[o4 + 3] = 255;

      const eo = pidx * 3;
      this.emitBuf[eo] = er;
      this.emitBuf[eo + 1] = eg;
      this.emitBuf[eo + 2] = eb;
    }
  }

  private applyEdgeAA(body: Uint8ClampedArray, W: number, H: number): void {
    const n = W * H;
    this.edgeMask.fill(0, 0, n);
    this.edgeNb.fill(0, 0, n);
    for (let y = 1; y < H - 1; y++) {
      const row = y * W;
      for (let x = 1; x < W - 1; x++) {
        const i = row + x;
        if (body[i * 4 + 3] === 0) continue;
        const nb =
          (body[(i - W - 1) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i - W) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i - W + 1) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i - 1) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i + 1) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i + W - 1) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i + W) * 4 + 3] > 0 ? 1 : 0) +
          (body[(i + W + 1) * 4 + 3] > 0 ? 1 : 0);
        if (nb < 8) {
          this.edgeMask[i] = 1;
          this.edgeNb[i] = nb;
        }
      }
    }
    for (let i = 0; i < n; i++) {
      if (!this.edgeMask[i]) continue;
      const alpha = (this.edgeNb[i] + 1) / 9;
      body[i * 4 + 3] = (alpha * 255 + 0.5) | 0;
    }
  }

  private computeLowresGlow(W: number, H: number, gain: number): { buf: Float32Array; gw: number; gh: number } | null {
    const gw = Math.max(4, Math.floor(W / GLOW_DOWN));
    const gh = Math.max(4, Math.floor(H / GLOW_DOWN));
    const s = new Float32Array(gw * gh * 3);
    const inv = 1 / (GLOW_DOWN * GLOW_DOWN);
    let maxVal = 0;

    for (let y = 0; y < H; y++) {
      const gy = Math.min(gh - 1, (y / GLOW_DOWN) | 0);
      const row = y * W;
      for (let x = 0; x < W; x++) {
        const eo = (row + x) * 3;
        const r = this.emitBuf[eo];
        const g = this.emitBuf[eo + 1];
        const b = this.emitBuf[eo + 2];
        if (r === 0 && g === 0 && b === 0) continue;
        const gx = Math.min(gw - 1, (x / GLOW_DOWN) | 0);
        const go = (gy * gw + gx) * 3;
        s[go] += r * inv;
        s[go + 1] += g * inv;
        s[go + 2] += b * inv;
        if (s[go] > maxVal) maxVal = s[go];
        if (s[go + 1] > maxVal) maxVal = s[go + 1];
        if (s[go + 2] > maxVal) maxVal = s[go + 2];
      }
    }
    if (maxVal < 1e-4) return null;
    const g1 = boxBlurRGB(boxBlurRGB(s, gw, gh, 2), gw, gh, 2);
    const g2 = boxBlurRGB(boxBlurRGB(g1, gw, gh, 4), gw, gh, 4);
    const out = new Float32Array(gw * gh * 3);
    for (let i = 0; i < out.length; i++) {
      out[i] = tonemapChannel((g1[i] * 0.85 + g2[i] * 1.3) * gain);
    }
    return { buf: out, gw, gh };
  }

  private drawGlowLayer(
    ctx: CanvasRenderingContext2D,
    glow: Float32Array,
    gw: number,
    gh: number,
    dx: number,
    dy: number,
    dw: number,
    dh: number,
    gain: number,
  ): void {
    const img = this.glowImg!;
    const d = img.data;
    for (let i = 0, p = 0; i < gw * gh; i++, p += 3) {
      const o = i * 4;
      d[o] = Math.min(255, (glow[p] * 255 * gain) | 0);
      d[o + 1] = Math.min(255, (glow[p + 1] * 255 * gain) | 0);
      d[o + 2] = Math.min(255, (glow[p + 2] * 255 * gain) | 0);
      d[o + 3] = 255;
    }
    this.glowCtx.putImageData(img, 0, 0);
    ctx.drawImage(this.glowCanvas, dx, dy, dw, dh);
  }

  private ensureStaticBust(W: number, H: number, cx: number, cy: number, r: number, primary: RGB, accent: RGB): StaticCache {
    const key = `${W}x${H}|${cx.toFixed(1)},${cy.toFixed(1)},${r.toFixed(1)}|${this.matcapKey}`;
    if (this.staticCache && this.staticCache.key === key) {
      return this.staticCache;
    }
    const bustVertCount = this.bustV.length / 3;
    const bxs = new Float32Array(bustVertCount);
    const bys = new Float32Array(bustVertCount);
    const biw = new Float32Array(bustVertCount);
    this.projectVertices(this.bustV, bustVertCount, bxs, bys, biw, cx, cy, r);
    this.rasterizeMesh(bxs, bys, biw, this.bustFaces, W, H, null);
    const body = new Uint8ClampedArray(W * H * 4);
    this.shadeInto(
      body,
      W,
      H,
      cx,
      cy,
      r,
      this.bustN,
      this.bustV,
      this.bustN,
      null,
      this.bustFaces,
      primary,
      accent,
      false,
    );
    this.applyEdgeAA(body, W, H);
    const glowRes = this.computeLowresGlow(W, H, 0.34);
    const cache: StaticCache = {
      key,
      body,
      zc: new Float32Array(this.zBuf),
      glow: glowRes ? glowRes.buf : null,
      gw: glowRes ? glowRes.gw : 0,
      gh: glowRes ? glowRes.gh : 0,
    };
    this.staticCache = cache;
    return cache;
  }

  render(
    ctx: CanvasRenderingContext2D,
    viewW: number,
    viewH: number,
    primary: RGB,
    accent: RGB,
    opts?: {
      showWireframe?: boolean;
      showBust?: boolean;
    },
  ): void {
    const t0 = performance.now();
    this.ensureMatcap(primary);

    const showBust = opts?.showBust ?? true;
    const showWireframe = opts?.showWireframe ?? false;

    // Fit figure cleanly inside stage with breathing room
    const r = showBust ? Math.min(viewW / 3.1, viewH / 4.05) : Math.min(viewW / 2.55, viewH / 2.75);
    const cx = viewW * 0.5;
    const cy = showBust ? viewH * 0.325 : viewH * 0.49;

    const scale = LEVEL_SCALE[this.level];
    const W = Math.max(88, Math.min(240, Math.round(VIEW_W * r * scale)));
    const H = Math.max(112, Math.min(315, Math.round(VIEW_H * r * scale)));
    const sx = W / (VIEW_W * r);
    const bx = W * 0.5;
    const by = H * (HEAD_UP / VIEW_H);
    const br = r * sx;

    this.ensureBuffers(W, H);
    const body = this.frameImg!.data;

    let zcache: Float32Array | null = null;
    let staticGlow: StaticCache | null = null;
    if (showBust) {
      staticGlow = this.ensureStaticBust(W, H, bx, by, br, primary, accent);
      body.set(staticGlow.body);
      zcache = staticGlow.zc;
    } else {
      body.fill(0);
    }

    this.poseMesh();
    this.projectVertices(this.P, this.mesh.nHead, this.xs, this.ys, this.iw, bx, by, br);
    this.rasterizeMesh(this.xs, this.ys, this.iw, this.faces, W, H, zcache);
    this.shadeInto(
      body,
      W,
      H,
      bx,
      by,
      br,
      this.N,
      this.v0,
      this.n0,
      this.ao,
      this.faces,
      primary,
      accent,
      true,
    );
    this.applyEdgeAA(body, W, H);

    // Optional soft neck fade in head-only mode
    if (!showBust) {
      const y0 = Math.max(0, Math.floor(by + 1.0 * br));
      const y1 = Math.min(H, Math.floor(by + 1.4 * br));
      for (let y = y0; y < y1; y++) {
        const k = 1 - ss(y0, y1, y);
        const row = y * W;
        for (let x = 0; x < W; x++) {
          body[(row + x) * 4 + 3] = (body[(row + x) * 4 + 3] * k) | 0;
        }
      }
      for (let y = y1; y < H; y++) {
        const row = y * W;
        for (let x = 0; x < W; x++) {
          body[(row + x) * 4 + 3] = 0;
        }
      }
    }

    const dynGlow = this.computeLowresGlow(W, H, 0.58);

    // Draw background aura & holographic rings onto target high-DPI canvas
    ctx.clearRect(0, 0, viewW, viewH);
    const pr255 = `${Math.round(primary[0] * 255)}, ${Math.round(primary[1] * 255)}, ${Math.round(primary[2] * 255)}`;
    const ac255 = `${Math.round(accent[0] * 255)}, ${Math.round(accent[1] * 255)}, ${Math.round(accent[2] * 255)}`;

    // Radial halo behind the sculpted head (exact avatar.py aura)
    const ar = r * 2.05;
    const aura = ctx.createRadialGradient(cx, cy, r * 0.08, cx, cy, ar);
    aura.addColorStop(0, `rgba(${pr255}, ${0.22 + 0.28 * this.glow})`);
    aura.addColorStop(0.42, `rgba(${ac255}, ${0.08 + 0.14 * this.glow})`);
    aura.addColorStop(1, 'rgba(7, 24, 43, 0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(cx, cy, ar, 0, Math.PI * 2);
    ctx.fill();

    // Subtle orbital rings matching NexHaat brand accent
    const drawRing = (rx: number, tilt: number, rot: number, alpha: number, dash: number[], color: string) => {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(rot);
      ctx.scale(1, tilt);
      ctx.strokeStyle = color;
      ctx.globalAlpha = alpha;
      ctx.lineWidth = 1.15;
      ctx.setLineDash(dash);
      ctx.beginPath();
      ctx.arc(0, 0, rx, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    };
    drawRing(r * 1.56, 0.3, this.t * 0.26, 0.3, [14, 9], `rgb(${pr255})`);
    drawRing(r * 1.8, 0.24, -this.t * 0.18 + 0.5, 0.22, [5, 11], `rgb(${ac255})`);

    // Composite the sculpted HoloAvatar software raster onto the display canvas
    const drawX = cx - VIEW_W * r * 0.5;
    const drawY = cy - HEAD_UP * r;
    const drawW = VIEW_W * r;
    const drawH = VIEW_H * r;

    this.workCtx.putImageData(this.frameImg!, 0, 0);
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(this.workCanvas, drawX, drawY, drawW, drawH);

    // Optional anatomical wireframe overlay derived from face_model.obj
    if (showWireframe) {
      ctx.save();
      ctx.strokeStyle = `rgba(${pr255}, 0.30)`;
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      const invS = 1 / sx;
      for (let i = 0; i < this.wireEdges.length; i += 2) {
        const a = this.wireEdges[i];
        const b = this.wireEdges[i + 1];
        if (this.N[a * 3 + 2] < -0.1 && this.N[b * 3 + 2] < -0.1) continue;
        ctx.moveTo(drawX + this.xs[a] * invS, drawY + this.ys[a] * invS);
        ctx.lineTo(drawX + this.xs[b] * invS, drawY + this.ys[b] * invS);
      }
      ctx.stroke();
      ctx.restore();
    }

    // Additive bloom (matches Qt CompositionMode_Plus in avatar.py)
    ctx.globalCompositeOperation = 'lighter';
    if (dynGlow) {
      this.drawGlowLayer(ctx, dynGlow.buf, dynGlow.gw, dynGlow.gh, drawX, drawY, drawW, drawH, 1.0);
    }
    if (staticGlow && staticGlow.glow) {
      const pulse = (0.78 + 0.45 * this.glow) / 0.78;
      this.drawGlowLayer(ctx, staticGlow.glow, staticGlow.gw, staticGlow.gh, drawX, drawY, drawW, drawH, pulse);
    }
    ctx.restore();

    // Adaptive quality scaling matching avatar.py _adapt()
    const ms = performance.now() - t0;
    if (ms > 22 && this.level > 0) this.level--;
    else if (ms < 8 && this.level < LEVEL_SCALE.length - 1) this.level++;
  }
}
