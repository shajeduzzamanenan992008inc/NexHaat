import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowUp,
  Grid3X3,
  Mic,
  MicOff,
  Play,
  Sparkles,
  Square,
  UserRound,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import {
  HoloAvatarEngine,
  type HoloAvatarState,
  type RGB,
  type VisemeFrame,
  buildVisemeSchedule,
} from '../lib/holoAvatarEngine';
import { speakText, stopSpeech } from '../lib/offlineVoice';
import {
  getSpeechErrorMessage,
  getSpeechLocale,
  getSpeechRecognitionConstructor,
  type BrowserSpeechRecognition,
} from '../lib/webSpeech';

type TintKey = 'nexhaat' | 'amber' | 'cyan';

interface TintPalette {
  key: TintKey;
  label: string;
  primary: RGB;
  accent: RGB;
  swatch: string;
}

interface AvatarMessage {
  id: string;
  role: 'user' | 'avatar';
  text: string;
}

const TINTS: TintPalette[] = [
  {
    key: 'nexhaat',
    label: 'NexHaat Blue',
    primary: [0.3, 0.57, 1.0], // #4D91FF
    accent: [1.0, 0.6, 0.0], // #FF9900
    swatch: 'linear-gradient(135deg, #1769FF 0%, #4D91FF 58%, #FF9900 100%)',
  },
  {
    key: 'amber',
    label: 'Sunset Amber',
    primary: [1.0, 0.62, 0.14], // #FF9E24
    accent: [0.3, 0.57, 1.0], // #4D91FF
    swatch: 'linear-gradient(135deg, #F85606 0%, #FF9900 62%, #4D91FF 100%)',
  },
  {
    key: 'cyan',
    label: 'Core Cyan',
    primary: [0.0, 0.85, 1.0], // classic app/ai/core/avatar.py cyan
    accent: [0.38, 0.72, 1.0],
    swatch: 'linear-gradient(135deg, #00A8E8 0%, #00D9FF 62%, #4D91FF 100%)',
  },
];

const QUICK_PROMPTS_EN = [
  'Show products under 500 BDT',
  'Which shop sells rice?',
  'Return & delivery policy',
];

const QUICK_PROMPTS_BN = [
  '৫০০ টাকার মধ্যে পণ্য দেখাও',
  'কোন দোকানে চাল পাওয়া যায়?',
  'ডেলিভারি ও রিটার্ন নীতিমালা কী?',
];

export const AIAvatarPanel: React.FC = () => {
  const { language, t, showToast } = useApp();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const engineRef = useRef<HoloAvatarEngine | null>(null);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const pointerRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const stateRef = useRef<HoloAvatarState>('idle');
  const tintRef = useRef<TintPalette>(TINTS[0]);
  const isRunningRef = useRef<boolean>(true);
  const showBustRef = useRef<boolean>(true);
  const showWireRef = useRef<boolean>(false);
  const visemeScheduleRef = useRef<VisemeFrame[]>([]);
  const visemeStartRef = useRef<number>(0);
  const speakFallbackTimerRef = useRef<number | null>(null);

  const [isRunning, setIsRunning] = useState(true);
  const [avatarState, setAvatarState] = useState<HoloAvatarState>('idle');
  const [tintKey, setTintKey] = useState<TintKey>('nexhaat');
  const [showBust, setShowBust] = useState(true);
  const [showWireframe, setShowWireframe] = useState(false);
  const [prompt, setPrompt] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [messages, setMessages] = useState<AvatarMessage[]>(() => [
    {
      id: 'welcome',
      role: 'avatar',
      text:
        language === 'bn'
          ? 'হ্যালো! আমি NexHaat AI Avatar। আমাকে লিখে বা ভয়েসে প্রশ্ন করুন—আমি সরাসরি উত্তর দিয়ে কথা বলব।'
          : 'Hello! I am the NexHaat AI Avatar. Ask me a question by voice or text and I will respond with live lip-sync.',
    },
  ]);

  const activeTint = TINTS.find((item) => item.key === tintKey) || TINTS[0];
  const latestReply = [...messages].reverse().find((m) => m.role === 'avatar')?.text ?? '';
  const quickPrompts = language === 'bn' ? QUICK_PROMPTS_BN : QUICK_PROMPTS_EN;

  useEffect(() => {
    stateRef.current = isRunning ? avatarState : 'paused';
  }, [avatarState, isRunning]);

  useEffect(() => {
    tintRef.current = activeTint;
  }, [activeTint]);

  useEffect(() => {
    isRunningRef.current = isRunning;
  }, [isRunning]);

  useEffect(() => {
    showBustRef.current = showBust;
  }, [showBust]);

  useEffect(() => {
    showWireRef.current = showWireframe;
  }, [showWireframe]);

  useEffect(() => {
    const el = chatScrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, isSending]);

  const clearSpeakTimer = () => {
    if (speakFallbackTimerRef.current !== null) {
      window.clearTimeout(speakFallbackTimerRef.current);
      speakFallbackTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      clearSpeakTimer();
      try {
        stopSpeech();
      } catch {}
      try {
        recognitionRef.current?.stop();
      } catch {}
      recognitionRef.current = null;
    };
  }, []);

  const handleStopSpeaking = useCallback(() => {
    clearSpeakTimer();
    try {
      stopSpeech();
    } catch {}
    visemeScheduleRef.current = [];
    setIsSpeaking(false);
    setAvatarState((cur) => (cur === 'speaking' ? 'idle' : cur));
  }, []);

  const speakResponse = useCallback(
    (text: string) => {
      const clean = text.replace(/\*\*/g, '').replace(/\s+/g, ' ').trim();
      if (!clean) return;
      clearSpeakTimer();
      try {
        stopSpeech();
      } catch {}

      const estDurationSec = Math.min(14, Math.max(1.8, clean.length * 0.064));
      visemeScheduleRef.current = buildVisemeSchedule(clean, estDurationSec);
      visemeStartRef.current = performance.now();
      setIsSpeaking(true);
      setAvatarState('speaking');
      engineRef.current?.glance(0, 0.04, 0.9);

      const finish = () => {
        clearSpeakTimer();
        visemeScheduleRef.current = [];
        setIsSpeaking(false);
        setAvatarState((cur) => (cur === 'speaking' ? 'idle' : cur));
      };

      const started = speakText(clean, {
        language: language === 'bn' ? 'bn' : 'en',
        onEnd: finish,
        onError: finish,
      });

      if (!started) {
        speakFallbackTimerRef.current = window.setTimeout(finish, Math.round(estDurationSec * 1000));
      } else {
        // Safety cap so UI never stays stuck in speaking state if SpeechSynthesis drops onEnd
        speakFallbackTimerRef.current = window.setTimeout(finish, Math.round((estDurationSec + 4) * 1000));
      }
    },
    [language],
  );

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
      engineRef.current?.glance(0, 0, 0.8);
    }
  };

  const submitPrompt = useCallback(
    async (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || isSending) return;
      if (!isRunning) setIsRunning(true);
      handleStopSpeaking();
      setPrompt('');
      setIsSending(true);
      setAvatarState('thinking');
      setMessages((prev) => [...prev.slice(-14), { id: `u-${Date.now()}`, role: 'user', text: trimmed }]);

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
        const reply =
          res.ok && answer && !shouldEscalate
            ? answer.replace(/\*\*/g, '')
            : language === 'bn'
              ? `আপনি বলেছেন: "${trimmed}"। আমি পণ্য, দাম, দোকান, কুপন এবং ডেলিভারি নীতিমালা নিয়ে সাহায্য করতে পারি।`
              : `You asked: "${trimmed}". Try asking for products under 500 BDT, shops selling rice, or delivery and return policy.`;

        setMessages((prev) => [...prev.slice(-14), { id: `a-${Date.now()}`, role: 'avatar', text: reply }]);
        speakResponse(reply);
      } catch {
        const offlineMsg =
          language === 'bn'
            ? `এই মুহূর্তে সার্ভার সংযোগ পাওয়া যায়নি; অফলাইন Avatar মোডে চলছি।`
            : `Unable to reach the marketplace AI backend right now; running in local avatar mode.`;
        setMessages((prev) => [...prev.slice(-14), { id: `a-${Date.now()}`, role: 'avatar', text: offlineMsg }]);
        speakResponse(offlineMsg);
      } finally {
        setIsSending(false);
      }
    },
    [handleStopSpeaking, isRunning, isSending, language, speakResponse],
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
        t('Speech recognition is not supported in this browser.', 'এই ব্রাউজারে ভয়েস রিকগনিশন সাপোর্টেড নয়।'),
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

  // Real Python-ported HoloAvatar render loop (MediaPipe 468-vertex mesh + matcap studio shading + bloom)
  useEffect(() => {
    const canvas = canvasRef.current;
    const stage = stageRef.current;
    if (!canvas || !stage) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const engine = new HoloAvatarEngine();
    engineRef.current = engine;

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    let rafId = 0;
    let lastTs = performance.now();
    let stageW = 480;
    let stageH = 420;

    const resize = () => {
      const w = Math.max(120, stage.clientWidth || 480);
      const h = Math.max(120, stage.clientHeight || 420);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      stageW = w;
      stageH = h;
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(stage);

    const drawFrame = (now: number) => {
      const dt = Math.min(0.06, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const state = stateRef.current;
      const palette = tintRef.current;
      const schedule = visemeScheduleRef.current;

      let viseme: VisemeFrame | null = null;
      let amp = 0.08;
      if (state === 'speaking') {
        if (schedule.length > 0) {
          const idx = Math.floor((now - visemeStartRef.current) / 20);
          viseme = schedule[Math.min(schedule.length - 1, Math.max(0, idx))];
          amp = Math.max(0.18, viseme.level);
        } else {
          amp = 0.55 + 0.35 * Math.abs(Math.sin(now * 0.011));
        }
      } else if (state === 'listening') {
        amp = 0.34 + 0.16 * Math.sin(now * 0.006);
      } else if (state === 'thinking') {
        amp = 0.42 + 0.1 * Math.sin(now * 0.005);
      } else if (state === 'paused') {
        amp = 0.0;
      }

      engine.step({
        dt: prefersReduced ? 0.001 : dt,
        amp,
        state,
        pointerX: prefersReduced ? 0 : pointerRef.current.x,
        pointerY: prefersReduced ? 0 : pointerRef.current.y,
        viseme,
        paused: !isRunningRef.current,
      });

      engine.render(ctx, stageW, stageH, palette.primary, palette.accent, {
        showBust: showBustRef.current,
        showWireframe: showWireRef.current,
      });

      if (!prefersReduced) {
        rafId = requestAnimationFrame(drawFrame);
      }
    };

    rafId = requestAnimationFrame(drawFrame);

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      engineRef.current = null;
    };
  }, []);

  const stateLabel: Record<HoloAvatarState, string> = {
    idle: t('Ready', 'প্রস্তুত'),
    listening: t('Listening', 'শুনছে'),
    thinking: t('Thinking', 'ভাবছে'),
    speaking: t('Speaking', 'কথা বলছে'),
    paused: t('Paused', 'বিরতি'),
  };

  return (
    <div className="ai-future-shell relative flex-1 flex flex-col lg:flex-row min-h-0 h-full w-full overflow-hidden p-3 sm:p-4 gap-3 sm:gap-4 text-[#0b1f3a] dark:text-[#f3f7ff]">
      <div className="ai-micro-grid pointer-events-none absolute inset-0" aria-hidden="true" />

      {/* Left / Main Focal Stage: Sculpted Python Core HoloAvatar */}
      <section
        ref={stageRef}
        aria-label={t('Interactive 3D holographic avatar stage', 'ইন্টারঅ্যাক্টিভ ৩ডি হোলোগ্রাফিক Avatar স্টেজ')}
        className="relative z-10 flex-1 min-h-[240px] min-w-0 rounded-[1.75rem] border border-[#1769ff]/20 dark:border-[#4d91ff]/25 bg-[radial-gradient(circle_at_50%_26%,#133666_0%,#0b1f3a_56%,#051324_100%)] shadow-[0_20px_56px_rgba(11,31,58,0.2)] dark:shadow-[0_24px_64px_rgba(0,0,0,0.52)] overflow-hidden select-none cursor-crosshair"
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
        onClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          if (rect.width > 0 && rect.height > 0) {
            const dx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
            const dy = -(((e.clientY - rect.top) / rect.height - 0.5) * 2);
            engineRef.current?.glance(dx, dy, 1.0);
          }
        }}
      >
        <canvas ref={canvasRef} className="block w-full h-full" />

        {/* Quiet unboxed top bar inside studio portal */}
        <div className="pointer-events-none absolute top-3.5 left-4 right-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-sky-100/85 tracking-wide">
            <span className="font-semibold text-white">
              {isRunning ? stateLabel[avatarState] : stateLabel.paused}
            </span>
            <span aria-hidden="true" className="text-sky-200/35">·</span>
            <span className="text-sky-200/65 hidden sm:inline">
              {t('NexHaat Core Avatar', 'NexHaat Core Avatar')}
            </span>
          </div>

          <div
            className="pointer-events-auto flex items-center gap-2"
            onClick={(e) => e.stopPropagation()}
          >
            {TINTS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setTintKey(item.key)}
                title={item.label}
                aria-label={`Set avatar color to ${item.label}`}
                aria-pressed={tintKey === item.key}
                className={`w-5 h-5 rounded-full transition-transform focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                  tintKey === item.key ? 'ring-2 ring-white scale-110' : 'opacity-70 hover:opacity-100'
                }`}
                style={{ background: item.swatch }}
              />
            ))}
          </div>
        </div>

        {/* Bottom Floating Stage Controls */}
        <div
          className="absolute bottom-3.5 left-1/2 -translate-x-1/2 flex items-center gap-1.5 rounded-2xl border border-[#4d91ff]/25 bg-[#07182b]/72 backdrop-blur-xl px-2 py-1.5 shadow-[0_12px_32px_rgba(3,11,22,0.5)] max-w-[calc(100%-1.5rem)]"
          onClick={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            onClick={handleToggleRun}
            aria-label={isRunning ? t('Pause avatar', 'Avatar থামান') : t('Run avatar', 'Avatar চালু করুন')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff] ${
              isRunning
                ? 'bg-gradient-to-r from-[#1769ff] to-[#4d91ff] text-white shadow-[0_4px_14px_rgba(23,105,255,0.4)] hover:brightness-110'
                : 'bg-emerald-600 text-white hover:bg-emerald-500'
            }`}
          >
            {isRunning ? <Square className="w-3.5 h-3.5 fill-current" /> : <Play className="w-3.5 h-3.5 fill-current" />}
            <span>{isRunning ? t('Pause', 'বিরতি') : t('Run', 'চালু')}</span>
          </button>

          <button
            type="button"
            onClick={handleToggleListen}
            aria-label={isListening ? t('Stop microphone', 'মাইক বন্ধ করুন') : t('Talk to avatar', 'কথা বলুন')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff] ${
              isListening
                ? 'bg-rose-500 text-white'
                : 'text-sky-100 hover:bg-white/10'
            }`}
          >
            {isListening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            <span>{isListening ? t('Stop', 'বন্ধ') : t('Talk', 'কথা বলুন')}</span>
          </button>

          <button
            type="button"
            onClick={() => (isSpeaking ? handleStopSpeaking() : speakResponse(latestReply))}
            aria-label={isSpeaking ? t('Mute avatar', 'আওয়াজ বন্ধ করুন') : t('Speak last reply', 'উত্তর শুনুন')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff] ${
              isSpeaking
                ? 'bg-[#ff9900] text-[#0b1f3a]'
                : 'text-sky-100 hover:bg-white/10'
            }`}
          >
            {isSpeaking ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{isSpeaking ? t('Mute', 'বন্ধ') : t('Speak', 'শুনুন')}</span>
          </button>

          <div className="w-px h-5 bg-white/15 mx-0.5" aria-hidden="true" />

          <button
            type="button"
            onClick={() => setShowBust((v) => !v)}
            aria-pressed={showBust}
            title={showBust ? t('Switch to head view', 'শুধু মাথা দেখুন') : t('Switch to bust view', 'বস্ট ভিউ দেখুন')}
            aria-label={showBust ? t('Head view', 'শুধু মাথা ভিউ') : t('Bust view', 'বস্ট ভিউ')}
            className={`w-8 h-8 rounded-xl flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff] ${
              showBust ? 'text-[#ffb340] bg-white/10' : 'text-sky-200/70 hover:bg-white/10 hover:text-white'
            }`}
          >
            <UserRound className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => setShowWireframe((v) => !v)}
            aria-pressed={showWireframe}
            title={t('Toggle face mesh wireframe', 'ফেস মেশ ওয়্যারফ্রেম চালু/বন্ধ')}
            aria-label={t('Toggle face mesh wireframe', 'ফেস মেশ ওয়্যারফ্রেম')}
            className={`w-8 h-8 rounded-xl flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff] ${
              showWireframe ? 'text-[#4d91ff] bg-white/10' : 'text-sky-200/70 hover:bg-white/10 hover:text-white'
            }`}
          >
            <Grid3X3 className="w-4 h-4" />
          </button>
        </div>
      </section>

      {/* Right (Desktop) / Bottom (Mobile) AI-Page-Styled Conversation Dock */}
      <aside className="relative z-10 w-full lg:w-[370px] xl:w-[400px] max-h-[42%] lg:max-h-none shrink-0 flex flex-col min-h-0 rounded-[1.75rem] border border-[#1769ff]/15 dark:border-[#4d91ff]/20 bg-white/60 dark:bg-[#0b1f3a]/58 backdrop-blur-2xl shadow-[0_14px_40px_rgba(23,105,255,0.08)] dark:shadow-[0_18px_46px_rgba(0,0,0,0.42)] overflow-hidden">
        <div className="px-4 py-3 border-b border-[#1769ff]/10 dark:border-[#4d91ff]/15 flex items-center gap-2.5 shrink-0">
          <span className={`ai-orb-future w-7 h-7 shrink-0 ${isSpeaking || isSending ? 'ai-orb-streaming' : ''}`}>
            <span className="w-full h-full rounded-full bg-white dark:bg-[#0b1f3a] flex items-center justify-center text-[#1769ff] dark:text-[#ffb340]">
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
            </span>
          </span>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold leading-tight text-[#0b1f3a] dark:text-white truncate">
              {t('Conversation', 'কথোপকথন')}
            </h2>
            <p className="text-[11px] text-[#53657c] dark:text-sky-200/65 truncate">
              {t('Voice and lip-sync replies', 'ভয়েস ও লিপ-সিঙ্কসহ উত্তর')}
            </p>
          </div>
        </div>

        <div ref={chatScrollRef} className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 py-3 space-y-3">
          {messages.map((msg) => (
            <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div
                className={
                  msg.role === 'user'
                    ? 'max-w-[88%] rounded-2xl rounded-br-md border border-[#1769ff]/20 dark:border-[#4d91ff]/30 bg-[#eaf2ff] dark:bg-[#1769ff]/25 text-[#0b1f3a] dark:text-[#f3f7ff] px-3.5 py-2 text-[13.5px] leading-relaxed'
                    : 'max-w-[92%] rounded-2xl rounded-bl-md border border-slate-200/80 dark:border-white/10 bg-white/85 dark:bg-[#07182b]/70 text-[#0b1f3a] dark:text-sky-50 px-3.5 py-2.5 text-[13.5px] leading-relaxed'
                }
              >
                <p className="whitespace-pre-wrap break-words">{msg.text}</p>
              </div>
            </div>
          ))}

          {isSending && (
            <div className="flex justify-start">
              <div className="rounded-2xl rounded-bl-md border border-slate-200/80 dark:border-white/10 bg-white/85 dark:bg-[#07182b]/70 px-3.5 py-2.5 flex items-center gap-1.5">
                <span className="ai-dot ai-dot-1" />
                <span className="ai-dot ai-dot-2" />
                <span className="ai-dot ai-dot-3" />
              </div>
            </div>
          )}

          {messages.length <= 1 && !isSending && (
            <div className="pt-1 flex flex-wrap gap-1.5">
              {quickPrompts.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => void submitPrompt(item)}
                  className="text-left rounded-xl border border-[#1769ff]/15 dark:border-[#4d91ff]/25 bg-white/75 dark:bg-white/[0.06] hover:bg-[#eaf2ff] dark:hover:bg-[#1769ff]/20 px-2.5 py-1.5 text-xs text-[#0b1f3a] dark:text-sky-100 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60"
                >
                  {item}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Exact NexHaat AI prism composer pill */}
        <div className="p-3 pt-2 shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submitPrompt(prompt);
            }}
            className={`ai-composer-prism ${isSending || isSpeaking ? 'ai-composer-prism-active' : ''}`}
          >
            <div className="ai-composer-inner px-2.5 py-1.5 flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleToggleListen}
                aria-label={isListening ? t('Stop dictation', 'মাইক বন্ধ করুন') : t('Voice input', 'ভয়েস ইনপুট')}
                className={`w-8 h-8 shrink-0 rounded-full flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60 ${
                  isListening
                    ? 'bg-rose-100 text-rose-600 dark:bg-rose-950/70 dark:text-rose-300'
                    : 'text-[#53657c] dark:text-sky-200/80 hover:bg-[#eaf2ff] dark:hover:bg-white/10'
                }`}
              >
                {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              </button>

              <input
                type="text"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                maxLength={1000}
                placeholder={t('Ask NexHaat AI Avatar...', 'NexHaat AI Avatar-কে জিজ্ঞাসা করুন...')}
                aria-label={t('Message AI Avatar', 'AI Avatar-কে মেসেজ লিখুন')}
                className="flex-1 min-w-0 bg-transparent px-1 py-1 text-[14px] text-[#0b1f3a] dark:text-white placeholder:text-slate-400 dark:placeholder:text-sky-200/50 focus:outline-none"
              />

              <button
                type="submit"
                disabled={!prompt.trim() || isSending}
                aria-label={t('Send message', 'মেসেজ পাঠান')}
                className={`w-8 h-8 shrink-0 rounded-full flex items-center justify-center transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ff9900]/70 ${
                  prompt.trim() && !isSending
                    ? 'bg-gradient-to-br from-[#1769ff] via-[#2b7cff] to-[#ff9900] text-white shadow-[0_6px_16px_rgba(23,105,255,0.4)] hover:brightness-110 active:scale-95'
                    : 'bg-slate-200 dark:bg-slate-700/70 text-slate-400 dark:text-slate-500 cursor-not-allowed'
                }`}
              >
                <ArrowUp className="w-4 h-4 stroke-[2.5]" />
              </button>
            </div>
          </form>
        </div>
      </aside>
    </div>
  );
};
