import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Mic,
  MicOff,
  Play,
  Send,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { speakText, stopSpeech } from '../lib/offlineVoice';
import {
  getSpeechErrorMessage,
  getSpeechLocale,
  getSpeechRecognitionConstructor,
  type BrowserSpeechRecognition,
} from '../lib/webSpeech';

type AvatarState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'paused';
type TintKey = 'blue' | 'orange' | 'cyan';

interface TintPalette {
  key: TintKey;
  label: string;
  primary: string;
  secondary: string;
  glow: string;
  swatch: string;
  rgb: [number, number, number];
  accentRgb: [number, number, number];
}

const TINTS: TintPalette[] = [
  {
    key: 'blue',
    label: 'NexHaat Blue',
    primary: '#4d91ff',
    secondary: '#1769ff',
    glow: 'rgba(77, 145, 255, 0.35)',
    swatch: '#1769ff',
    rgb: [77, 145, 255],
    accentRgb: [255, 153, 0],
  },
  {
    key: 'orange',
    label: 'Sunset Amber',
    primary: '#ffb340',
    secondary: '#f85606',
    glow: 'rgba(255, 153, 0, 0.35)',
    swatch: '#ff9900',
    rgb: [255, 179, 64],
    accentRgb: [77, 145, 255],
  },
  {
    key: 'cyan',
    label: 'Holo Cyan',
    primary: '#67e8f9',
    secondary: '#06b6d4',
    glow: 'rgba(6, 182, 212, 0.35)',
    swatch: '#06b6d4',
    rgb: [103, 232, 249],
    accentRgb: [167, 139, 250],
  },
];

interface Point3D {
  x: number;
  y: number;
  z: number;
}

function buildHeadMesh(): { vertices: Point3D[]; edges: Array<[number, number]> } {
  const vertices: Point3D[] = [];
  const edges: Array<[number, number]> = [];
  const latSteps = 15;
  const lonSteps = 22;

  for (let i = 0; i <= latSteps; i++) {
    const v = i / latSteps;
    const phi = v * Math.PI; // 0 = top crown, PI = chin base
    const sinP = Math.sin(phi);
    const cosP = Math.cos(phi);

    // Sculpt anatomical head contour (wider cranium, tapered jawline, slight cheek & brow)
    let rx = 0.78;
    let rz = 0.88;
    if (v > 0.56) {
      const jawT = (v - 0.56) / 0.44;
      rx *= 1 - 0.36 * jawT * jawT;
      rz *= 1 - 0.28 * jawT;
    } else if (v < 0.3) {
      rx *= 0.94 + 0.06 * (v / 0.3);
    }

    for (let j = 0; j < lonSteps; j++) {
      const theta = (j / lonSteps) * Math.PI * 2;
      const sinT = Math.sin(theta);
      const cosT = Math.cos(theta);

      let x = rx * sinP * sinT;
      const y = -1.08 * cosP;
      let z = rz * sinP * cosT;

      // Subtle nose bridge projection on front center
      if (cosT > 0.75 && v > 0.36 && v < 0.64) {
        const noseV = 1 - Math.abs(v - 0.52) / 0.14;
        const noseH = Math.max(0, (cosT - 0.75) / 0.25);
        z += Math.max(0, noseV) * noseH * 0.18;
      }

      // Subtle brow ridge & eye sockets
      if (cosT > 0.45 && v > 0.33 && v < 0.46) {
        const eyeSide = Math.abs(Math.abs(sinT) - 0.35);
        if (eyeSide < 0.2) {
          z -= (0.2 - eyeSide) * 0.28;
        }
      }

      // Subtle chin contour
      if (cosT > 0.6 && v > 0.74 && v < 0.92) {
        z += 0.07 * (cosT - 0.6);
      }

      // Flatten very back slightly for sleek HoloAvatar silhouette
      if (cosT < -0.2) {
        x *= 0.96;
      }

      vertices.push({ x, y, z });
    }
  }

  for (let i = 0; i <= latSteps; i++) {
    for (let j = 0; j < lonSteps; j++) {
      const cur = i * lonSteps + j;
      const nextLon = i * lonSteps + ((j + 1) % lonSteps);
      edges.push([cur, nextLon]);
      if (i < latSteps) {
        const nextLat = (i + 1) * lonSteps + j;
        edges.push([cur, nextLat]);
      }
    }
  }

  return { vertices, edges };
}

const HEAD_MESH = buildHeadMesh();

export const AIAvatarPanel: React.FC = () => {
  const { language, t, showToast } = useApp();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const pointerRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const stateRef = useRef<AvatarState>('idle');
  const tintRef = useRef<TintPalette>(TINTS[0]);
  const isRunningRef = useRef<boolean>(true);
  const speechEnergyRef = useRef<number>(0);

  const [isRunning, setIsRunning] = useState(true);
  const [avatarState, setAvatarState] = useState<AvatarState>('idle');
  const [tintKey, setTintKey] = useState<TintKey>('blue');
  const [prompt, setPrompt] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [replyText, setReplyText] = useState<string>(
    language === 'bn'
      ? 'হ্যালো! আমি NexHaat AI Avatar। কিছু জিজ্ঞাসা করুন বা Speak বাটনে চাপ দিন।'
      : 'Hello! I am the NexHaat AI Avatar. Ask me a question or press Speak to see me respond.',
  );

  const activeTint = TINTS.find((item) => item.key === tintKey) || TINTS[0];

  useEffect(() => {
    stateRef.current = isRunning ? avatarState : 'paused';
  }, [avatarState, isRunning]);

  useEffect(() => {
    tintRef.current = activeTint;
  }, [activeTint]);

  useEffect(() => {
    isRunningRef.current = isRunning;
  }, [isRunning]);

  // Clean up speech & mic on unmount
  useEffect(() => {
    return () => {
      try {
        stopSpeech();
      } catch {}
      try {
        recognitionRef.current?.stop();
      } catch {}
      recognitionRef.current = null;
    };
  }, []);

  const speakResponse = useCallback(
    (text: string) => {
      const clean = text.trim();
      if (!clean) return;
      try {
        stopSpeech();
      } catch {}
      setIsSpeaking(true);
      setAvatarState('speaking');
      speechEnergyRef.current = 1;

      const finish = () => {
        setIsSpeaking(false);
        speechEnergyRef.current = 0;
        setAvatarState((cur) => (cur === 'speaking' ? 'idle' : cur));
      };

      const started = speakText(clean, {
        language: language === 'bn' ? 'bn' : 'en',
        onEnd: finish,
        onError: finish,
      });

      if (!started) {
        // Fallback visual lip-sync animation when browser SpeechSynthesis is unavailable
        const duration = Math.min(5200, Math.max(1800, clean.length * 45));
        window.setTimeout(finish, duration);
      }
    },
    [language],
  );

  const handleStopSpeaking = useCallback(() => {
    try {
      stopSpeech();
    } catch {}
    setIsSpeaking(false);
    speechEnergyRef.current = 0;
    setAvatarState((cur) => (cur === 'speaking' ? 'idle' : cur));
  }, []);

  const handleToggleRun = () => {
    if (isRunning) {
      handleStopSpeaking();
      try {
        recognitionRef.current?.stop();
      } catch {}
      setIsListening(false);
      setIsRunning(false);
      setAvatarState('paused');
    } else {
      setIsRunning(true);
      setAvatarState('idle');
    }
  };

  const submitPrompt = useCallback(
    async (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || isSending) return;
      if (!isRunning) setIsRunning(true);
      setPrompt('');
      setIsSending(true);
      setAvatarState('thinking');

      try {
        const res = await fetch('/api/v1/ai/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: trimmed,
            prompt: trimmed,
            language: language === 'bn' ? 'bn' : 'en',
          }),
        });
        const data = await res.json().catch(() => ({}));
        const answer =
          (typeof data?.data?.answer === 'string' && data.data.answer.trim()) ||
          (typeof data?.answer === 'string' && data.answer.trim()) ||
          (typeof data?.reply === 'string' && data.reply.trim()) ||
          (typeof data?.response === 'string' && data.response.trim()) ||
          (typeof data?.data?.reply === 'string' && data.data.reply.trim()) ||
          (typeof data?.message === 'string' && data.message.trim()) ||
          '';

        const shouldEscalate = Boolean(data?.data?.should_escalate);
        if (res.ok && answer && !shouldEscalate) {
          const cleanAnswer = answer.replace(/\*\*/g, '');
          setReplyText(cleanAnswer);
          speakResponse(cleanAnswer);
        } else {
          const fallbackMsg =
            language === 'bn'
              ? `আপনি বলেছেন: "${trimmed}"। আমি NexHaat পণ্য, দাম, দোকান, কুপন এবং ডেলিভারি নীতিমালা নিয়ে সরাসরি সাহায্য করতে পারি!`
              : `You asked: "${trimmed}". I can answer NexHaat questions right away — try asking for products under 500 BDT, the cheapest item, shops selling rice, or active coupons!`;
          setReplyText(fallbackMsg);
          speakResponse(fallbackMsg);
        }
      } catch {
        const offlineMsg =
          language === 'bn'
            ? `আপনি বলেছেন: "${trimmed}"। এই মুহূর্তে সার্ভার সংযোগ পাওয়া যায়নি; অফলাইন Avatar মোডে চলছি।`
            : `You asked: "${trimmed}". Unable to reach the marketplace AI backend right now; running in local avatar mode.`;
        setReplyText(offlineMsg);
        speakResponse(offlineMsg);
      } finally {
        setIsSending(false);
      }
    },
    [isRunning, isSending, language, speakResponse],
  );

  const handleToggleListen = () => {
    if (isListening) {
      try {
        recognitionRef.current?.stop();
      } catch {}
      setIsListening(false);
      setAvatarState((cur) => (cur === 'listening' ? 'idle' : cur));
      return;
    }

    const SpeechCtor = getSpeechRecognitionConstructor();
    if (!SpeechCtor) {
      showToast(
        t(
          'Speech recognition is not supported in this browser.',
          'এই ব্রাউজারে ভয়েস রিকগনিশন সাপোর্টেড নয়।',
        ),
        'error',
      );
      return;
    }

    if (!isRunning) setIsRunning(true);
    handleStopSpeaking();

    try {
      const rec = new SpeechCtor();
      rec.lang = getSpeechLocale(language === 'bn' ? 'bn' : 'en');
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onstart = () => {
        setIsListening(true);
        setAvatarState('listening');
      };
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim() || '';
        if (transcript) {
          void submitPrompt(transcript);
        }
      };
      rec.onerror = (event) => {
        const message = getSpeechErrorMessage(event.error, language === 'bn' ? 'bn' : 'en');
        if (message) showToast(message, 'error');
        setIsListening(false);
        setAvatarState('idle');
      };
      rec.onend = () => {
        setIsListening(false);
        setAvatarState((cur) => (cur === 'listening' ? 'idle' : cur));
      };
      recognitionRef.current = rec;
      rec.start();
    } catch {
      showToast(t('Could not start microphone.', 'মাইক্রোফোন চালু করা যায়নি।'), 'error');
      setIsListening(false);
      setAvatarState('idle');
    }
  };

  // Real-time 3D holographic wireframe head renderer (inspired by app/ai/core/avatar.py HoloAvatar)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    let rafId = 0;
    let tPhase = 0;
    let blinkTimer = 2.6;
    let blinkAmount = 0;
    let lastTs = performance.now();

    const resize = () => {
      const parent = canvas.parentElement;
      const w = parent?.clientWidth || 640;
      const h = parent?.clientHeight || 420;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.floor(w * dpr));
      canvas.height = Math.max(1, Math.floor(h * dpr));
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    const ro = new ResizeObserver(resize);
    if (canvas.parentElement) ro.observe(canvas.parentElement);

    const drawFrame = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const w = canvas.clientWidth || 640;
      const h = canvas.clientHeight || 420;
      const cx = w / 2;
      const cy = h / 2 - 6;
      const scale = Math.min(w, h) * 0.31;

      const state = stateRef.current;
      const palette = tintRef.current;
      const [pr, pg, pb] = palette.rgb;
      const [ar, ag, ab] = palette.accentRgb;

      if (!prefersReduced && isRunningRef.current) {
        tPhase += dt * (state === 'thinking' ? 2.1 : state === 'speaking' ? 1.55 : 1.0);
        blinkTimer -= dt;
        if (blinkTimer <= 0) {
          blinkAmount = 1;
          blinkTimer = 2.5 + Math.random() * 2.8;
        }
        blinkAmount = Math.max(0, blinkAmount - dt * 6.5);
      }

      const activeEnergy =
        state === 'speaking'
          ? 0.55 + 0.45 * Math.abs(Math.sin(tPhase * 8.2)) * (0.65 + 0.35 * Math.sin(tPhase * 13.7))
          : state === 'listening'
            ? 0.45 + 0.3 * Math.sin(tPhase * 4.5)
            : state === 'thinking'
              ? 0.6
              : state === 'paused'
                ? 0.08
                : 0.22;

      ctx.clearRect(0, 0, w, h);

      // Subtle holographic radial ambient glow
      const auraR = scale * (1.75 + activeEnergy * 0.45);
      const aura = ctx.createRadialGradient(cx, cy, scale * 0.1, cx, cy, auraR);
      aura.addColorStop(0, `rgba(${pr}, ${pg}, ${pb}, ${0.24 + activeEnergy * 0.16})`);
      aura.addColorStop(0.55, `rgba(${ar}, ${ag}, ${ab}, ${0.06 + activeEnergy * 0.05})`);
      aura.addColorStop(1, 'rgba(7, 24, 43, 0)');
      ctx.fillStyle = aura;
      ctx.beginPath();
      ctx.arc(cx, cy, auraR, 0, Math.PI * 2);
      ctx.fill();

      // Subtle horizontal scanlines
      ctx.fillStyle = `rgba(${pr}, ${pg}, ${pb}, 0.035)`;
      for (let sy = 0; sy < h; sy += 6) {
        ctx.fillRect(0, sy, w, 1);
      }

      // Orbital HUD rings
      const drawRing = (radius: number, tilt: number, rot: number, alpha: number, dash: number[], color: string) => {
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(rot);
        ctx.scale(1, tilt);
        ctx.strokeStyle = color;
        ctx.globalAlpha = alpha;
        ctx.lineWidth = 1.4;
        ctx.setLineDash(dash);
        ctx.beginPath();
        ctx.arc(0, 0, radius, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      };

      drawRing(scale * 1.52, 0.34, tPhase * 0.32, 0.38, [12, 8], palette.primary);
      drawRing(scale * 1.72, 0.24, -tPhase * 0.22 + 0.6, 0.28, [4, 10], `rgb(${ar}, ${ag}, ${ab})`);
      drawRing(scale * 1.32, 0.94, tPhase * 0.15, 0.16 + activeEnergy * 0.14, [24, 16], palette.primary);

      // Compute head rotation (gentle auto-sway + pointer gaze)
      const yaw =
        (prefersReduced || !isRunningRef.current ? 0 : Math.sin(tPhase * 0.55) * 0.22) +
        pointerRef.current.x * 0.28;
      const pitch =
        (prefersReduced || !isRunningRef.current ? 0 : Math.sin(tPhase * 0.8) * 0.06) +
        pointerRef.current.y * 0.18;
      const bobY = prefersReduced || !isRunningRef.current ? 0 : Math.sin(tPhase * 1.4) * 5;

      const cosY = Math.cos(yaw);
      const sinY = Math.sin(yaw);
      const cosX = Math.cos(pitch);
      const sinX = Math.sin(pitch);

      const project = (pt: Point3D) => {
        // Rotate Y then X
        const x1 = pt.x * cosY + pt.z * sinY;
        const z1 = -pt.x * sinY + pt.z * cosY;
        const y2 = pt.y * cosX - z1 * sinX;
        const z2 = pt.y * sinX + z1 * cosX;
        const fov = 3.6;
        const persp = fov / (fov - z2);
        return {
          sx: cx + x1 * scale * persp,
          sy: cy + bobY + y2 * scale * persp,
          z: z2,
          persp,
        };
      };

      const projected = HEAD_MESH.vertices.map(project);

      // Draw head wireframe edges with depth fade
      ctx.lineWidth = 0.9;
      for (const [a, b] of HEAD_MESH.edges) {
        const pa = projected[a];
        const pb2 = projected[b];
        const avgZ = (pa.z + pb2.z) * 0.5;
        if (avgZ < -0.55) continue;
        const depthAlpha = Math.max(0.05, Math.min(0.65, (avgZ + 0.9) * 0.34));
        ctx.strokeStyle = `rgba(${pr}, ${pg}, ${pb}, ${depthAlpha * (0.72 + activeEnergy * 0.35)})`;
        ctx.beginPath();
        ctx.moveTo(pa.sx, pa.sy);
        ctx.lineTo(pb2.sx, pb2.sy);
        ctx.stroke();
      }

      // Draw glowing landmark vertices on front hemisphere
      for (let i = 0; i < projected.length; i += 2) {
        const p = projected[i];
        if (p.z < 0.05) continue;
        const alpha = Math.min(0.85, p.z * 0.72);
        ctx.fillStyle = `rgba(${pr}, ${pg}, ${pb}, ${alpha})`;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, 1.35 * p.persp, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw holographic eyes with blink animation
      const eyeOpen = Math.max(0.12, 1 - Math.sin(blinkAmount * Math.PI));
      const eyeColor =
        state === 'listening'
          ? 'rgb(52, 211, 153)'
          : state === 'thinking'
            ? `rgb(${ar}, ${ag}, ${ab})`
            : palette.primary;

      for (const side of [-1, 1]) {
        const eyeP = project({ x: side * 0.27, y: -0.14, z: 0.72 });
        const eyeW = 14 * eyeP.persp * (scale / 120);
        const eyeH = 6.2 * eyeP.persp * (scale / 120) * eyeOpen;

        ctx.save();
        ctx.shadowColor = eyeColor;
        ctx.shadowBlur = state === 'paused' ? 4 : 18;
        ctx.fillStyle = eyeColor;
        ctx.beginPath();
        ctx.ellipse(eyeP.sx, eyeP.sy, eyeW, Math.max(1.2, eyeH), 0, 0, Math.PI * 2);
        ctx.fill();

        // Crisp iris core
        if (eyeOpen > 0.35) {
          ctx.fillStyle = '#ffffff';
          ctx.beginPath();
          ctx.arc(eyeP.sx, eyeP.sy, Math.max(2, eyeH * 0.48), 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }

      // Draw voice-reactive lip-sync mouth contour & equalizer bars
      const mouthCenter = project({ x: 0, y: 0.36, z: 0.7 });
      const mouthHalfW = 24 * mouthCenter.persp * (scale / 120);
      const mouthOpen =
        state === 'speaking'
          ? 4 + activeEnergy * 15
          : state === 'listening'
            ? 3 + activeEnergy * 5
            : 2.2;

      ctx.save();
      ctx.strokeStyle = state === 'speaking' ? `rgb(${ar}, ${ag}, ${ab})` : palette.primary;
      ctx.shadowColor = ctx.strokeStyle;
      ctx.shadowBlur = 12;
      ctx.lineWidth = 2;

      const bars = 9;
      for (let b = 0; b < bars; b++) {
        const norm = (b / (bars - 1)) * 2 - 1;
        const bx = mouthCenter.sx + norm * mouthHalfW;
        const envelope = 1 - norm * norm * 0.75;
        const wave =
          state === 'speaking'
            ? Math.abs(Math.sin(tPhase * 12 + b * 0.85))
            : state === 'listening'
              ? Math.abs(Math.sin(tPhase * 5 + b * 0.6)) * 0.6
              : state === 'thinking'
                ? Math.abs(Math.sin(tPhase * 6 + b * 1.1)) * 0.5
                : 0.12;
        const bh = Math.max(2, mouthOpen * envelope * (0.4 + wave * 1.1));
        ctx.beginPath();
        ctx.moveTo(bx, mouthCenter.sy - bh * 0.5);
        ctx.lineTo(bx, mouthCenter.sy + bh * 0.5);
        ctx.stroke();
      }
      ctx.restore();

      // Vertical sweep scan line (softly feathered horizontally)
      if (!prefersReduced && isRunningRef.current) {
        const sweepY = cy - scale * 1.05 + ((tPhase * 75) % (scale * 2.1));
        const halfW = scale * 0.92;
        const hGrad = ctx.createLinearGradient(cx - halfW, sweepY, cx + halfW, sweepY);
        hGrad.addColorStop(0, `rgba(${pr}, ${pg}, ${pb}, 0)`);
        hGrad.addColorStop(0.5, `rgba(${pr}, ${pg}, ${pb}, 0.24)`);
        hGrad.addColorStop(1, `rgba(${pr}, ${pg}, ${pb}, 0)`);
        ctx.strokeStyle = hGrad;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(cx - halfW, sweepY);
        ctx.lineTo(cx + halfW, sweepY);
        ctx.stroke();
      }

      rafId = requestAnimationFrame(drawFrame);
    };

    rafId = requestAnimationFrame(drawFrame);

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, []);

  const stateBadgeText: Record<AvatarState, string> = {
    idle: t('Running · Idle', 'চালু আছে · প্রস্তুত'),
    listening: t('Listening...', 'শুনছে...'),
    thinking: t('Thinking...', 'ভাবছে...'),
    speaking: t('Speaking...', 'কথা বলছে...'),
    paused: t('Paused', 'বিরতি'),
  };

  return (
    <div className="flex-1 flex flex-col min-h-0 w-full bg-[radial-gradient(circle_at_50%_20%,#102c54_0%,#07182b_62%,#030b16_100%)] text-white overflow-hidden">
      {/* Holographic Avatar Stage */}
      <div
        className="relative flex-1 min-h-[280px] w-full flex flex-col items-center justify-center overflow-hidden"
        onPointerMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          if (rect.width > 0 && rect.height > 0) {
            pointerRef.current = {
              x: ((e.clientX - rect.left) / rect.width - 0.5) * 2,
              y: ((e.clientY - rect.top) / rect.height - 0.5) * 2,
            };
          }
        }}
        onPointerLeave={() => {
          pointerRef.current = { x: 0, y: 0 };
        }}
      >
        <canvas ref={canvasRef} className="w-full h-full block" />

        {/* Subtle status chip & tint picker */}
        <div className="absolute top-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
          <div className="pointer-events-auto inline-flex items-center gap-2 rounded-full border border-white/15 bg-[#07182b]/75 backdrop-blur-md px-3 py-1.5 text-xs font-medium text-sky-100">
            <span
              className={`w-2 h-2 rounded-full ${
                !isRunning
                  ? 'bg-slate-400'
                  : avatarState === 'listening'
                    ? 'bg-emerald-400 animate-pulse'
                    : avatarState === 'speaking'
                      ? 'bg-[#ffb340] animate-pulse'
                      : 'bg-[#4d91ff]'
              }`}
            />
            <span>{isRunning ? stateBadgeText[avatarState] : stateBadgeText.paused}</span>
          </div>

          <div className="pointer-events-auto inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-[#07182b]/75 backdrop-blur-md px-2 py-1">
            {TINTS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setTintKey(item.key)}
                title={item.label}
                aria-label={`Set avatar theme to ${item.label}`}
                className={`w-5 h-5 rounded-full border-2 transition-transform ${
                  tintKey === item.key ? 'border-white scale-110' : 'border-transparent opacity-70 hover:opacity-100'
                }`}
                style={{ backgroundColor: item.swatch }}
              />
            ))}
          </div>
        </div>

        {/* Live caption bubble */}
        <div className="absolute bottom-3 left-1/2 -translate-x-1/2 w-[min(92%,720px)] rounded-2xl border border-white/15 bg-[#07182b]/80 backdrop-blur-xl px-4 py-2.5 text-center shadow-2xl">
          <p className="text-xs sm:text-sm text-sky-50 leading-relaxed line-clamp-3">{replyText}</p>
        </div>
      </div>

      {/* Controls & Prompt Bar */}
      <div className="shrink-0 border-t border-white/10 bg-[#061526]/95 backdrop-blur-xl px-3 sm:px-6 py-3 space-y-2.5">
        <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-center gap-2">
          <button
            type="button"
            onClick={handleToggleRun}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition-all shadow-md ${
              isRunning
                ? 'bg-[#1769ff] hover:bg-[#1458d6] text-white'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white'
            }`}
          >
            {isRunning ? <Square className="w-3.5 h-3.5 fill-current" /> : <Play className="w-3.5 h-3.5 fill-current" />}
            <span>{isRunning ? t('Stop Avatar', 'Avatar থামান') : t('Run Avatar', 'Avatar চালু করুন')}</span>
          </button>

          <button
            type="button"
            onClick={handleToggleListen}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold border transition-colors ${
              isListening
                ? 'bg-emerald-600 border-emerald-400 text-white'
                : 'bg-white/10 hover:bg-white/15 border-white/15 text-sky-50'
            }`}
          >
            {isListening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            <span>{isListening ? t('Stop Mic', 'মাইক বন্ধ') : t('Talk', 'কথা বলুন')}</span>
          </button>

          {isSpeaking ? (
            <button
              type="button"
              onClick={handleStopSpeaking}
              className="inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold bg-amber-500 hover:bg-amber-600 text-slate-950 transition-colors"
            >
              <VolumeX className="w-3.5 h-3.5" />
              <span>{t('Mute', 'বন্ধ করুন')}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => speakResponse(replyText)}
              className="inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold bg-white/10 hover:bg-white/15 border border-white/15 text-sky-50 transition-colors"
            >
              <Volume2 className="w-3.5 h-3.5" />
              <span>{t('Speak', 'শুনুন')}</span>
            </button>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void submitPrompt(prompt);
          }}
          className="max-w-4xl mx-auto flex items-center gap-2"
        >
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            maxLength={1000}
            placeholder={t('Ask NexHaat AI Avatar anything...', 'NexHaat AI Avatar-কে কিছু জিজ্ঞাসা করুন...')}
            aria-label={t('Ask AI Avatar', 'AI Avatar-কে জিজ্ঞাসা করুন')}
            className="flex-1 min-w-0 rounded-full bg-white/10 border border-white/15 px-4 py-2 text-sm text-white placeholder:text-sky-200/55 focus:outline-none focus:ring-2 focus:ring-[#4d91ff]"
          />
          <button
            type="submit"
            disabled={!prompt.trim() || isSending}
            aria-label="Send to avatar"
            className="w-10 h-10 shrink-0 rounded-full bg-gradient-to-br from-[#1769ff] to-[#ff9900] text-white flex items-center justify-center disabled:opacity-40 hover:brightness-110 transition"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>

        <p className="text-[11px] text-center text-sky-200/55">
          {t(
            'Interactive holographic avatar running in-browser (Web Canvas2D + Speech).',
            'ব্রাউজারে চলমান ইন্টারঅ্যাক্টিভ হোলোগ্রাফিক Avatar (Canvas2D ও ভয়েস)।',
          )}
        </p>
      </div>
    </div>
  );
};
