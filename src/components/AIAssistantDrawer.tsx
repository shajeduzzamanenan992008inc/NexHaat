import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useApp } from '../context/AppContext';
import { useMotionPresence } from '../lib/useMotionPresence';
import { 
  Sparkles, X, Send, Bot, User, ShoppingBag, 
  Trash2, Mic, MicOff, Video, Image as ImageIcon, 
  Music, Search, MapPin, FlaskConical, Play, Square, 
  Volume2, RefreshCw, Film, ExternalLink, Radio, Disc,
  CheckCircle2, ArrowLeft
} from 'lucide-react';
import { UnifiedAiChat } from './UnifiedAiChat';
import { AIAvatarPanel } from './AIAvatarPanel';

type StudioTab = 'chat' | 'avatar' | 'voice' | 'transcribe' | 'visual' | 'music' | 'science';

const MAX_AI_PROMPT_LENGTH = 8_000;
const MAX_AI_HISTORY_MESSAGES = 40;

function isSafeGroundingUrl(value: unknown): value is string {
  if (typeof value !== 'string') return false;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password;
  } catch {
    return false;
  }
}

function normalizeGroundingSources(value: unknown): Array<{ uri: string; title: string }> {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 12).flatMap((item: unknown) => {
    if (!item || typeof item !== 'object') return [];
    const entry = item as Record<string, unknown>;
    if (!isSafeGroundingUrl(entry.uri)) return [];
    return [{
      uri: entry.uri,
      title: typeof entry.title === 'string' ? entry.title.slice(0, 160) : entry.uri,
    }];
  });
}

function normalizeGroundingPlaces(value: unknown): Array<{ uri: string; title: string; reviewSnippets?: string[] }> {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 12).flatMap((item: unknown) => {
    if (!item || typeof item !== 'object') return [];
    const entry = item as Record<string, unknown>;
    if (!isSafeGroundingUrl(entry.uri)) return [];
    const reviewSnippets = Array.isArray(entry.reviewSnippets)
      ? entry.reviewSnippets
        .filter((snippet): snippet is string => typeof snippet === 'string')
        .slice(0, 3)
        .map((snippet) => snippet.slice(0, 500))
      : [];
    return [{
      uri: entry.uri,
      title: typeof entry.title === 'string' ? entry.title.slice(0, 160) : 'View on Google Maps',
      reviewSnippets,
    }];
  });
}

export const AIAssistantDrawer: React.FC = () => {
  const { 
    isAIAssistantOpen, 
    setIsAIAssistantOpen, 
    aiMessages, 
    sendAIMessage,
    addAIResponse,
    products, 
    addToCart, 
    navigateToProduct, 
    formatPrice, 
    t,
    showToast,
    clearAIChat,
  } = useApp();

  const [activeTab, setActiveTab] = useState<StudioTab>('chat');
  const [isExpanded, setIsExpanded] = useState(false);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const { isPresent, isExiting } = useMotionPresence(isAIAssistantOpen);

  useEffect(() => {
    if (overlayRef.current) overlayRef.current.inert = isExiting || !isAIAssistantOpen;
  }, [isAIAssistantOpen, isExiting]);

  useEffect(() => {
    if (!isAIAssistantOpen) return;
    const prevBodyOverflow = document.body.style.overflow;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsAIAssistantOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevBodyOverflow;
      document.documentElement.style.overflow = prevHtmlOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isAIAssistantOpen, setIsAIAssistantOpen]);

  // Chat settings
  const [chatModel, setChatModel] = useState<'gemini-3.8-flash' | 'gemini-4-argon' | 'gemini-3.1-flash-lite'>('gemini-3.8-flash');
  const [chatRole, setChatRole] = useState<'shopping' | 'chef' | 'seller' | 'qa'>('shopping');
  const [useSearchGrounding, setUseSearchGrounding] = useState(false);
  const [useMapsGrounding, setUseMapsGrounding] = useState(false);

  // Grounding results
  const [groundingSources, setGroundingSources] = useState<Array<{ uri: string; title: string }>>([]);
  const [groundingPlaces, setGroundingPlaces] = useState<Array<{ uri: string; title: string; reviewSnippets?: string[] }>>([]);

  // Voice Live API
  const [isLiveActive, setIsLiveActive] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string>('Ready to connect');
  const liveWsRef = useRef<WebSocket | null>(null);
  const liveAudioCtxRef = useRef<AudioContext | null>(null);
  const liveStreamRef = useRef<MediaStream | null>(null);

  // Audio Transcribe
  const [isRecording, setIsRecording] = useState(false);
  const [transcribedText, setTranscribedText] = useState('');
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  // Visual Studio (Image & Video)
  const [visualMode, setVisualMode] = useState<'generate-image' | 'edit-image' | 'generate-video' | 'animate-image'>('generate-image');
  const [visualPrompt, setVisualPrompt] = useState('');
  const [aspectRatio, setAspectRatio] = useState<'1:1' | '16:9' | '9:16' | '4:3'>('1:1');
  const [selectedImageBase64, setSelectedImageBase64] = useState<string | null>(null);
  const [generatedImageUrl, setGeneratedImageUrl] = useState<string | null>(null);
  const [generatedVideoUrl, setGeneratedVideoUrl] = useState<string | null>(null);
  const [visualStatus, setVisualStatus] = useState<string | null>(null);

  // Music Studio (Lyria)
  const [musicPrompt, setMusicPrompt] = useState('');
  const [musicModel, setMusicModel] = useState<'lyria-3-clip-preview' | 'lyria-3-pro-preview'>('lyria-3-clip-preview');
  const [generatedMusicUrl, setGeneratedMusicUrl] = useState<string | null>(null);
  const [musicLyrics, setMusicLyrics] = useState<string | null>(null);

  // Bioscience Lab
  const [scienceCompound, setScienceCompound] = useState('Formaldehyde');
  const [scienceProduct, setScienceProduct] = useState('Wild-Caught Padma Ilish (1.2kg)');
  const [scienceResult, setScienceResult] = useState<any>(null);
  const [scienceAnalysisText, setScienceAnalysisText] = useState<string | null>(null);

  useEffect(() => {
    if (isAIAssistantOpen && activeTab === 'chat') {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [aiMessages, isAIAssistantOpen, activeTab]);

  // Clean up Live session on unmount
  useEffect(() => {
    return () => {
      if (liveWsRef.current) {
        liveWsRef.current.close();
        liveWsRef.current = null;
      }
      if (liveStreamRef.current) {
        liveStreamRef.current.getTracks().forEach(t => t.stop());
        liveStreamRef.current = null;
      }
      if (liveAudioCtxRef.current) {
        liveAudioCtxRef.current.close();
        liveAudioCtxRef.current = null;
      }
    };
  }, []);

  if (!isPresent) return null;

  // Chat submit
  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userText = input.trim();
    if (userText.length > MAX_AI_PROMPT_LENGTH) {
      showToast(
        t('Keep your question under 8,000 characters.', 'প্রশ্নটি ৮,০০০ অক্ষরের মধ্যে লিখুন।'),
        'warning',
      );
      return;
    }

    const lastMessage = aiMessages[aiMessages.length - 1];
    const retryingLastMessage = lastMessage?.sender === 'user' && lastMessage.text === userText;
    const priorMessages = retryingLastMessage ? aiMessages.slice(0, -1) : aiMessages;
    const history = priorMessages.slice(-MAX_AI_HISTORY_MESSAGES).map((message) => ({
      sender: message.sender,
      text: message.text,
    }));

    if (!retryingLastMessage) sendAIMessage(userText);
    setIsLoading(true);
    setGroundingSources([]);
    setGroundingPlaces([]);

    try {
      let assistantText = '';
      if (useSearchGrounding) {
        const res = await fetch('/api/gemini/search-grounding', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt: userText }),
        });
        const data = await res.json().catch(() => ({})) as Record<string, unknown>;
        if (!res.ok) {
          throw new Error(typeof data.error === 'string' ? data.error : t('Search request failed.', 'সার্চ অনুরোধ ব্যর্থ হয়েছে।'));
        }
        setGroundingSources(normalizeGroundingSources(data.sources));
        assistantText = typeof data.text === 'string' ? data.text.trim() : '';
      } else if (useMapsGrounding) {
        const res = await fetch('/api/gemini/maps-grounding', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ 
            prompt: userText,
            latitude: 23.8103, // Dhaka coords default
            longitude: 90.4125
          }),
        });
        const data = await res.json().catch(() => ({})) as Record<string, unknown>;
        if (!res.ok) {
          throw new Error(typeof data.error === 'string' ? data.error : t('Maps request failed.', 'ম্যাপ অনুরোধ ব্যর্থ হয়েছে।'));
        }
        setGroundingPlaces(normalizeGroundingPlaces(data.places));
        assistantText = typeof data.text === 'string' ? data.text.trim() : '';
      } else {
        const chatRes = await fetch('/api/gemini/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            prompt: userText,
            messages: history,
            model: chatModel,
            role: chatRole,
          }),
        });
        const data = await chatRes.json().catch(() => ({})) as Record<string, unknown>;
        if (!chatRes.ok) {
          throw new Error(typeof data.error === 'string' ? data.error : t('Chat request failed.', 'চ্যাট অনুরোধ ব্যর্থ হয়েছে।'));
        }
        assistantText = typeof data.reply === 'string'
          ? data.reply.trim()
          : typeof data.text === 'string'
            ? data.text.trim()
            : '';
      }

      if (!assistantText) throw new Error(t('AI did not return a response. Try again.', 'AI কোনো উত্তর দেয়নি। আবার চেষ্টা করুন।'));
      addAIResponse(assistantText);
      setInput('');
    } catch (err: any) {
      const message = err instanceof Error && err.message
        ? err.message
        : t('AI could not be reached. Your question is still here to retry.', 'AI-তে সংযোগ করা যায়নি। আবার চেষ্টা করতে আপনার প্রশ্নটি রাখা হয়েছে।');
      showToast(message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  // Audio Transcribe Handler
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunksRef.current = [];
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        const reader = new FileReader();
        reader.readAsDataURL(audioBlob);
        reader.onloadend = async () => {
          const base64Audio = reader.result as string;
          setIsLoading(true);
          showToast(t('Transcribing audio with gemini-3.5-transcribe...', 'অডিও ট্রান্সক্রিপশন চলছে...'), 'info');
          try {
            const res = await fetch('/api/gemini/transcribe', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ audioData: base64Audio, mimeType: 'audio/webm' }),
            });
            const data = await res.json();
            if (data.text) {
              setTranscribedText(data.text);
              showToast(t('Transcription completed!', 'ট্রান্সক্রিপশন সফল হয়েছে!'), 'success');
            } else if (data.error) {
              showToast(data.error, 'error');
            }
          } catch (e: any) {
            showToast(e.message || 'Transcription failed', 'error');
          } finally {
            setIsLoading(false);
          }
        };
      };

      mediaRecorder.start();
      setIsRecording(true);
      showToast(t('Recording audio... Speak now', 'রেকর্ডিং হচ্ছে... কথা বলুন'), 'info');
    } catch (err: any) {
      showToast(t('Microphone access denied', 'মাইক্রোফোনের অনুমতি মেলেনি'), 'error');
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current.stream.getTracks().forEach(track => track.stop());
      setIsRecording(false);
    }
  };

  // Real-Time Live Voice API
  const startLiveSession = async () => {
    try {
      setLiveStatus('Connecting to gemini-3.8-live...');
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${protocol}//${window.location.host}/live`;
      const ws = new WebSocket(wsUrl);
      liveWsRef.current = ws;

      const audioCtx = new AudioContext({ sampleRate: 24000 });
      liveAudioCtxRef.current = audioCtx;

      ws.onopen = async () => {
        setIsLiveActive(true);
        setLiveStatus('Connected! Speak to Gemini Live');
        showToast(t('Live voice conversation connected!', 'লাইভ ভয়েস সহকারী সংযুক্ত হয়েছে!'), 'success');

        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        liveStreamRef.current = stream;

        const inputCtx = new AudioContext({ sampleRate: 16000 });
        const source = inputCtx.createMediaStreamSource(stream);
        const processor = inputCtx.createScriptProcessor(4096, 1, 1);
        source.connect(processor);
        processor.connect(inputCtx.destination);

        processor.onaudioprocess = (e) => {
          if (ws.readyState === WebSocket.OPEN) {
            const inputData = e.inputBuffer.getChannelData(0);
            const pcm16 = new Int16Array(inputData.length);
            for (let i = 0; i < inputData.length; i++) {
              pcm16[i] = Math.max(-32768, Math.min(32767, Math.floor(inputData[i] * 32767)));
            }
            const base64 = btoa(String.fromCharCode(...new Uint8Array(pcm16.buffer)));
            ws.send(JSON.stringify({ audio: base64 }));
          }
        };
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.audio) {
            // Play 24kHz audio chunk
            const binary = atob(msg.audio);
            const bytes = new Uint8Array(binary.length);
            for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
            const int16 = new Int16Array(bytes.buffer);
            const float32 = new Float32Array(int16.length);
            for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

            const buffer = audioCtx.createBuffer(1, float32.length, 24000);
            buffer.copyToChannel(float32, 0);
            const src = audioCtx.createBufferSource();
            src.buffer = buffer;
            src.connect(audioCtx.destination);
            src.start();
          }
          if (msg.interrupted) {
            setLiveStatus('Interrupted by user speech');
          }
          if (msg.error) {
            setLiveStatus(`Live notice: ${msg.error}`);
          }
        } catch (e) {
          console.error('Live parse error:', e);
        }
      };

      ws.onclose = () => {
        setIsLiveActive(false);
        setLiveStatus('Disconnected');
      };
    } catch (err: any) {
      console.error('Failed to start Live session:', err);
      setLiveStatus(`Failed: ${err.message}`);
      setIsLiveActive(false);
    }
  };

  const stopLiveSession = () => {
    if (liveWsRef.current) {
      liveWsRef.current.close();
      liveWsRef.current = null;
    }
    if (liveStreamRef.current) {
      liveStreamRef.current.getTracks().forEach(t => t.stop());
      liveStreamRef.current = null;
    }
    if (liveAudioCtxRef.current) {
      liveAudioCtxRef.current.close();
      liveAudioCtxRef.current = null;
    }
    setIsLiveActive(false);
    setLiveStatus('Session ended');
  };

  // Image & Video Studio Trigger
  const handleVisualSubmit = async () => {
    if (!visualPrompt.trim() && (visualMode === 'generate-image' || visualMode === 'generate-video')) {
      showToast('Please enter a description prompt', 'warning');
      return;
    }

    setIsLoading(true);
    setVisualStatus('Generating with Gemini multimodal engine...');

    try {
      if (visualMode === 'generate-image') {
        const res = await fetch('/api/gemini/generate-image', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt: visualPrompt, aspectRatio, imageSize: '1K' }),
        });
        const data = await res.json();
        if (data.imageUrl) {
          setGeneratedImageUrl(data.imageUrl);
          setVisualStatus(`Generated using ${data.model || 'gemini-nano-banana-2.1'}`);
          showToast('Image generated successfully!', 'success');
        } else {
          setVisualStatus(data.error || 'Image generation completed');
        }
      } else if (visualMode === 'edit-image') {
        if (!selectedImageBase64) {
          showToast('Please select or upload an image to edit', 'warning');
          setIsLoading(false);
          return;
        }
        const res = await fetch('/api/gemini/edit-image', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt: visualPrompt, sourceImage: selectedImageBase64, aspectRatio }),
        });
        const data = await res.json();
        if (data.imageUrl) {
          setGeneratedImageUrl(data.imageUrl);
          setVisualStatus(`Edited with ${data.model || 'gemini-nano-banana-2.1'}`);
          showToast('Image edit completed!', 'success');
        } else {
          setVisualStatus(data.error || 'Edit finished');
        }
      } else if (visualMode === 'generate-video') {
        const res = await fetch('/api/gemini/generate-video', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt: visualPrompt, aspectRatio: aspectRatio === '9:16' ? '9:16' : '16:9' }),
        });
        const data = await res.json();
        if (data.videoUrl) {
          setGeneratedVideoUrl(data.videoUrl);
          setVisualStatus('Video rendered with gemini-omni-1.1-flash');
          showToast('Video generated successfully!', 'success');
        } else {
          setVisualStatus(data.error || data.message || 'Processing status received');
        }
      } else if (visualMode === 'animate-image') {
        if (!selectedImageBase64) {
          showToast('Please upload an image to animate into video', 'warning');
          setIsLoading(false);
          return;
        }
        const res = await fetch('/api/gemini/animate-image', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ 
            prompt: visualPrompt, 
            sourceImage: selectedImageBase64, 
            aspectRatio: aspectRatio === '9:16' ? '9:16' : '16:9' 
          }),
        });
        const data = await res.json();
        if (data.videoUrl) {
          setGeneratedVideoUrl(data.videoUrl);
          setVisualStatus('Animation created with gemini-omni-1.1-flash');
          showToast('Image animated into video!', 'success');
        } else {
          setVisualStatus(data.error || data.message || 'Animation finished');
        }
      }
    } catch (e: any) {
      setVisualStatus(`Error: ${e.message}`);
      showToast(e.message || 'Visual operation failed', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  // Music Studio Trigger (Lyria)
  const handleMusicSubmit = async () => {
    if (!musicPrompt.trim()) {
      showToast('Please enter a musical description or mood', 'warning');
      return;
    }
    setIsLoading(true);
    showToast(t(`Generating track with ${musicModel}...`, 'সংগীত তৈরি হচ্ছে...'), 'info');
    try {
      const res = await fetch('/api/gemini/generate-music', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: musicPrompt, model: musicModel }),
      });
      const data = await res.json();
      if (data.audioUrl) {
        setGeneratedMusicUrl(data.audioUrl);
        setMusicLyrics(data.lyrics || null);
        showToast('Music track generated successfully!', 'success');
      } else {
        showToast(data.error || 'Music generation notice', 'warning');
      }
    } catch (e: any) {
      showToast(e.message || 'Music generation failed', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  // Bioscience Analysis Trigger
  const handleScienceSubmit = async () => {
    setIsLoading(true);
    try {
      // 1. PubChem lookup
      const pubRes = await fetch(`/api/science/pubchem/${encodeURIComponent(scienceCompound)}`);
      if (pubRes.ok) {
        const pData = await pubRes.json();
        setScienceResult(pData);
      }

      // 2. Food science safety analysis
      const analysisRes = await fetch('/api/science/analyze-product', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          productName: scienceProduct,
          category: 'Fresh produce & Fish',
          details: `Target chemical: ${scienceCompound}`,
        }),
      });
      const aData = await analysisRes.json();
      setScienceAnalysisText(aData.analysis || null);
      showToast('Bioscience analysis complete!', 'success');
    } catch (e: any) {
      showToast(e.message || 'Science query failed', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const overlayNode = (
    <div
      ref={overlayRef}
      className={`ai-fullscreen-overlay fixed inset-0 w-full h-full min-h-0 max-w-none max-h-none z-50 bg-[#eaf2ff] dark:bg-[#07182b] flex flex-col overflow-hidden ${
        isExiting ? 'motion-overlay-exit pointer-events-none' : ''
      }`}
      aria-hidden={isExiting || !isAIAssistantOpen}
    >
      {activeTab === 'chat' ? (
        <UnifiedAiChat
          onCloseDrawer={() => setIsAIAssistantOpen(false)}
          onOpenStudioMode={(mode) => setActiveTab(mode)}
        />
      ) : (
        <div className="flex-1 flex flex-col min-h-0 min-w-0 w-full h-full bg-[#f3f7ff] dark:bg-[#07182b] text-neutral-900 dark:text-neutral-100">
          {/* Calm minimal header for Avatar, Voice & Studio modes */}
          <header
            className={`h-[52px] px-3 sm:px-4 flex items-center justify-between shrink-0 ${
              activeTab === 'avatar'
                ? 'ai-brand-rule bg-[#f3f7ff]/80 dark:bg-[#07182b]/75 backdrop-blur-xl text-[#0b1f3a] dark:text-sky-100'
                : 'border-b border-slate-200 dark:border-slate-800 bg-[#f3f7ff] dark:bg-[#0b1f3a]'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                onClick={() => {
                  if (activeTab === 'voice' && isLiveActive) stopLiveSession();
                  setActiveTab('chat');
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60 ${
                  activeTab === 'avatar'
                    ? 'text-[#0b1f3a] dark:text-sky-100 hover:bg-[#1769ff]/10 dark:hover:bg-white/[0.08]'
                    : 'text-neutral-700 dark:text-neutral-200 hover:bg-neutral-100 dark:hover:bg-neutral-800'
                }`}
              >
                <ArrowLeft className="w-4 h-4 shrink-0" />
                <span>{t('Back to chat', 'চ্যাটে ফিরুন')}</span>
              </button>
              {activeTab === 'avatar' ? (
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-slate-300 dark:text-sky-200/25 select-none" aria-hidden="true">·</span>
                  <span className="text-sm sm:text-[15px] font-semibold tracking-tight bg-gradient-to-r from-[#0b1f3a] via-[#1769ff] to-[#f85606] dark:from-white dark:via-[#6ba6ff] dark:to-[#ffb340] bg-clip-text text-transparent truncate">
                    {t('NexHaat AI Avatar', 'NexHaat AI Avatar')}
                  </span>
                </div>
              ) : (
                <span className="text-sm font-semibold truncate">
                  {activeTab === 'voice'
                    ? t('Voice Chat', 'ভয়েস চ্যাট')
                    : activeTab === 'transcribe'
                      ? 'Transcribe Audio'
                      : activeTab === 'visual'
                        ? 'Visual & Video Studio'
                        : activeTab === 'music'
                          ? 'Music Studio'
                          : 'Bioscience Lab'}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => {
                if (isLiveActive) stopLiveSession();
                setIsAIAssistantOpen(false);
              }}
              aria-label="Close AI assistant"
              className={`w-9 h-9 rounded-lg flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60 ${
                activeTab === 'avatar'
                  ? 'text-[#53657c] dark:text-sky-200/80 hover:text-[#0b1f3a] dark:hover:text-white hover:bg-[#1769ff]/10 dark:hover:bg-white/[0.1]'
                  : 'text-neutral-500 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800'
              }`}
            >
              <X className="w-5 h-5" />
            </button>
          </header>

          <div className={`flex-1 flex flex-col min-h-0 w-full ${activeTab === 'avatar' ? 'overflow-hidden' : 'overflow-y-auto'}`}>

          {/* TAB: Holographic AI Avatar */}
          {activeTab === 'avatar' && <AIAvatarPanel />}

          {/* TAB 2: Live Voice (gemini-3.8-live) */}
          {activeTab === 'voice' && (
            <div className="flex-1 p-6 flex flex-col items-center justify-center text-center space-y-6 bg-slate-50">
              <div className="relative">
                <div className={`w-28 h-28 rounded-full flex items-center justify-center transition-all ${
                  isLiveActive 
                    ? 'bg-emerald-500 text-white shadow-xl shadow-emerald-500/30 scale-105 animate-pulse' 
                    : 'bg-slate-200 text-slate-500'
                }`}>
                  <Radio className="w-12 h-12" />
                </div>
                {isLiveActive && (
                  <span className="absolute -top-1 -right-1 w-6 h-6 rounded-full bg-emerald-400 border-2 border-white animate-ping" />
                )}
              </div>

              <div>
                <h3 className="text-lg font-bold text-ink">Real-Time Voice API</h3>
                <p className="text-xs font-semibold text-emerald-600 uppercase mt-0.5">Model: gemini-3.8-live</p>
                <p className="text-xs text-muted max-w-sm mt-2">
                  Stream high-frequency bidirectional audio (16kHz mic capture, 24kHz audio synthesis) with low latency.
                </p>
              </div>

              <div className="p-3 rounded-xl bg-white border border-slate-200 w-full max-w-sm text-xs font-medium text-slate-700">
                <span className="font-bold">Status:</span> {liveStatus}
              </div>

              <div className="flex gap-3">
                {!isLiveActive ? (
                  <button
                    onClick={startLiveSession}
                    className="neu-button px-6 py-3 bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm rounded-xl flex items-center gap-2 shadow-md"
                  >
                    <Play className="w-4 h-4" />
                    <span>Start Live Conversation</span>
                  </button>
                ) : (
                  <button
                    onClick={stopLiveSession}
                    className="neu-button px-6 py-3 bg-rose-600 hover:bg-rose-700 text-white font-bold text-sm rounded-xl flex items-center gap-2 shadow-md"
                  >
                    <Square className="w-4 h-4" />
                    <span>End Voice Session</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {/* TAB 3: Audio Transcribe (gemini-3.5-transcribe) */}
          {activeTab === 'transcribe' && (
            <div className="flex-1 p-6 space-y-5 overflow-y-auto bg-slate-50">
              <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <h3 className="font-bold text-sm text-ink">Microphone Speech-to-Text</h3>
                    <p className="text-xs font-semibold text-amber-600">Model: gemini-3.5-transcribe</p>
                  </div>
                  <span className="p-2 rounded-xl bg-amber-50 text-amber-600">
                    <Mic className="w-5 h-5" />
                  </span>
                </div>
                <p className="text-xs text-muted mb-4">
                  Record audio in Bengali or English through your microphone and receive an exact high-precision transcript.
                </p>

                <div className="flex items-center gap-3">
                  {!isRecording ? (
                    <button
                      onClick={startRecording}
                      disabled={isLoading}
                      className="px-4 py-2.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold rounded-xl flex items-center gap-2 shadow-sm"
                    >
                      <Mic className="w-4 h-4" />
                      <span>Start Recording</span>
                    </button>
                  ) : (
                    <button
                      onClick={stopRecording}
                      className="px-4 py-2.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-xl flex items-center gap-2 shadow-sm animate-pulse"
                    >
                      <MicOff className="w-4 h-4" />
                      <span>Stop & Transcribe</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Transcript Display */}
              <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-2">
                <h4 className="font-bold text-xs text-slate-500 uppercase">Transcribed Output</h4>
                <div className="min-h-[120px] p-3 rounded-xl bg-slate-50 border border-slate-200 text-sm text-ink">
                  {transcribedText || <span className="text-slate-400 italic">No audio transcribed yet. Tap "Start Recording" above.</span>}
                </div>
                {transcribedText && (
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(transcribedText);
                      showToast('Transcript copied to clipboard!', 'success');
                    }}
                    className="text-xs text-primary font-bold hover:underline"
                  >
                    Copy to Clipboard
                  </button>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: Visual Studio & Omni Video */}
          {activeTab === 'visual' && (
            <div className="flex-1 p-5 space-y-4 overflow-y-auto bg-slate-50">
              <div className="p-3 bg-white rounded-xl border border-slate-200 flex flex-wrap gap-2 text-xs font-semibold">
                <button
                  onClick={() => setVisualMode('generate-image')}
                  className={`px-3 py-1.5 rounded-lg ${visualMode === 'generate-image' ? 'bg-[#1769ff] text-white shadow-sm' : 'bg-slate-100 text-slate-700'}`}
                >
                  Create Image (Banana 2.1)
                </button>
                <button
                  onClick={() => setVisualMode('edit-image')}
                  className={`px-3 py-1.5 rounded-lg ${visualMode === 'edit-image' ? 'bg-[#1769ff] text-white shadow-sm' : 'bg-slate-100 text-slate-700'}`}
                >
                  Edit Image (Banana 2.1)
                </button>
                <button
                  onClick={() => setVisualMode('generate-video')}
                  className={`px-3 py-1.5 rounded-lg ${visualMode === 'generate-video' ? 'bg-[#1769ff] text-white shadow-sm' : 'bg-slate-100 text-slate-700'}`}
                >
                  Text to Video (Omni Flash)
                </button>
                <button
                  onClick={() => setVisualMode('animate-image')}
                  className={`px-3 py-1.5 rounded-lg ${visualMode === 'animate-image' ? 'bg-[#1769ff] text-white shadow-sm' : 'bg-slate-100 text-slate-700'}`}
                >
                  Animate Image to Video
                </button>
              </div>

              {/* Form */}
              <div className="p-4 bg-white rounded-2xl border border-slate-200 space-y-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-slate-700">Aspect Ratio:</span>
                  <div className="flex gap-2">
                    {(['1:1', '16:9', '9:16', '4:3'] as const).map(ratio => (
                      <button
                        key={ratio}
                        type="button"
                        onClick={() => setAspectRatio(ratio)}
                        className={`px-2 py-0.5 rounded text-[11px] font-bold ${aspectRatio === ratio ? 'bg-primary text-white' : 'bg-slate-100 text-slate-600'}`}
                      >
                        {ratio}
                      </button>
                    ))}
                  </div>
                </div>

                {(visualMode === 'edit-image' || visualMode === 'animate-image') && (
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">Upload Source Photo:</label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) {
                          const reader = new FileReader();
                          reader.onloadend = () => setSelectedImageBase64(reader.result as string);
                          reader.readAsDataURL(file);
                        }
                      }}
                      className="text-xs file:mr-2 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-slate-100 file:text-xs file:font-bold"
                    />
                    {selectedImageBase64 && (
                      <img src={selectedImageBase64} alt="Source" className="w-24 h-24 object-cover rounded-lg border mt-2" />
                    )}
                  </div>
                )}

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    {visualMode === 'generate-video' ? 'Video Motion Prompt:' : 'Prompt Description:'}
                  </label>
                  <textarea
                    rows={3}
                    value={visualPrompt}
                    onChange={(e) => setVisualPrompt(e.target.value)}
                    placeholder="e.g. Fresh Padma Ilish fish on crushed ice with water droplets and morning sunlight..."
                    className="w-full p-2.5 text-xs border border-slate-200 rounded-xl focus:border-primary focus:outline-hidden"
                  />
                </div>

                <button
                  onClick={handleVisualSubmit}
                  disabled={isLoading}
                  className="w-full py-2.5 bg-gradient-to-r from-[#0b1f3a] via-[#1769ff] to-[#4d91ff] hover:brightness-110 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
                >
                  {isLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                  <span>Render Visual Asset</span>
                </button>

                {visualStatus && (
                  <p className="text-[11px] text-slate-500 font-medium text-center">{visualStatus}</p>
                )}
              </div>

              {/* Result Preview */}
              {generatedImageUrl && (
                <div className="p-4 bg-white rounded-2xl border border-slate-200 space-y-2">
                  <h4 className="font-bold text-xs text-slate-700">Generated Image Preview</h4>
                  <img src={generatedImageUrl} alt="Generated" className="w-full rounded-xl object-contain max-h-72" />
                </div>
              )}

              {generatedVideoUrl && (
                <div className="p-4 bg-white rounded-2xl border border-slate-200 space-y-2">
                  <h4 className="font-bold text-xs text-slate-700">Generated Video Preview (Omni Flash)</h4>
                  <video src={generatedVideoUrl} controls autoPlay loop className="w-full rounded-xl max-h-72" />
                </div>
              )}
            </div>
          )}

          {/* TAB 5: Music Studio (Lyria) */}
          {activeTab === 'music' && (
            <div className="flex-1 p-6 space-y-5 overflow-y-auto bg-slate-50">
              <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="font-bold text-sm text-ink">Lyria Music Generator</h3>
                    <p className="text-xs font-semibold text-[#f85606]">Model: lyria-3-clip-preview / pro</p>
                  </div>
                  <span className="p-2 rounded-xl bg-[#fff7ec] text-[#f85606]">
                    <Music className="w-5 h-5" />
                  </span>
                </div>

                <div className="flex gap-2 text-xs">
                  <button
                    onClick={() => setMusicModel('lyria-3-clip-preview')}
                    className={`px-3 py-1.5 rounded-lg font-bold ${musicModel === 'lyria-3-clip-preview' ? 'bg-[#f85606] text-white' : 'bg-slate-100 text-slate-700'}`}
                  >
                    30s Clip (lyria-3-clip-preview)
                  </button>
                  <button
                    onClick={() => setMusicModel('lyria-3-pro-preview')}
                    className={`px-3 py-1.5 rounded-lg font-bold ${musicModel === 'lyria-3-pro-preview' ? 'bg-[#f85606] text-white' : 'bg-slate-100 text-slate-700'}`}
                  >
                    Full Track (lyria-3-pro-preview)
                  </button>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">Track Vibe / Instructions:</label>
                  <input
                    type="text"
                    value={musicPrompt}
                    onChange={(e) => setMusicPrompt(e.target.value)}
                    placeholder="e.g. Traditional Bangladeshi Baul folk rhythm with Ektara and acoustic tabla..."
                    className="w-full px-3 py-2 text-xs border border-slate-200 rounded-xl focus:border-[#f85606] focus:outline-hidden"
                  />
                </div>

                <button
                  onClick={handleMusicSubmit}
                  disabled={isLoading}
                  className="w-full py-2.5 bg-gradient-to-r from-[#ff9900] to-[#f85606] hover:brightness-105 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
                >
                  {isLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Disc className="w-4 h-4" />}
                  <span>Generate Music Track</span>
                </button>
              </div>

              {generatedMusicUrl && (
                <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-3">
                  <h4 className="font-bold text-xs text-[#f85606] flex items-center gap-1.5">
                    <Volume2 className="w-4 h-4" />
                    <span>Play Generated Audio</span>
                  </h4>
                  <audio src={generatedMusicUrl} controls className="w-full" />
                  {musicLyrics && (
                    <div className="p-3 bg-[#fff7ec] rounded-xl text-xs text-slate-700 whitespace-pre-wrap">
                      <span className="font-bold block text-[#0b1f3a] mb-1">Generated Lyrics / Notes:</span>
                      {musicLyrics}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 6: Bioscience Lab (Science Skill) */}
          {activeTab === 'science' && (
            <div className="flex-1 p-5 space-y-4 overflow-y-auto bg-slate-50">
              <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="font-bold text-sm text-ink">Agro-Food Bioscience Inspector</h3>
                    <p className="text-xs font-semibold text-rose-600">DeepMind Science Skills & PubChem API</p>
                  </div>
                  <span className="p-2 rounded-xl bg-rose-50 text-rose-600">
                    <FlaskConical className="w-5 h-5" />
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Product Subject:</label>
                    <select
                      value={scienceProduct}
                      onChange={(e) => setScienceProduct(e.target.value)}
                      className="w-full p-2 border border-slate-200 rounded-lg bg-slate-50 text-xs font-semibold"
                    >
                      <option value="Wild-Caught Padma Ilish (1.2kg)">Wild Padma Ilish</option>
                      <option value="Rajshahi Fazli Mango 5kg Crate">Rajshahi Fazli Mango</option>
                      <option value="Pure Kachi Ghani Mustard Oil 1L">Kachi Ghani Mustard Oil</option>
                      <option value="Dinajpur Chinigura Aromatic Rice">Chinigura Rice</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Chemical Compound (PubChem):</label>
                    <select
                      value={scienceCompound}
                      onChange={(e) => setScienceCompound(e.target.value)}
                      className="w-full p-2 border border-slate-200 rounded-lg bg-slate-50 text-xs font-semibold"
                    >
                      <option value="Formaldehyde">Formaldehyde (Formalin)</option>
                      <option value="Calcium Carbide">Calcium Carbide</option>
                      <option value="Curcumin">Curcumin (Turmeric)</option>
                      <option value="Capsaicin">Capsaicin (Chili)</option>
                      <option value="Allyl isothiocyanate">Allyl isothiocyanate (Mustard)</option>
                    </select>
                  </div>
                </div>

                <button
                  onClick={handleScienceSubmit}
                  disabled={isLoading}
                  className="w-full py-2.5 bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
                >
                  {isLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <FlaskConical className="w-4 h-4" />}
                  <span>Inspect Compound & Food Chemistry</span>
                </button>
              </div>

              {/* PubChem Result Card */}
              {scienceResult && (
                <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-2 text-xs">
                  <div className="flex items-center justify-between border-b pb-2">
                    <span className="font-bold text-rose-800 text-sm">{scienceResult.name}</span>
                    <span className="text-[11px] bg-rose-100 text-rose-800 font-bold px-2 py-0.5 rounded">CID: {scienceResult.cid}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-slate-600 pt-1">
                    <div><span className="font-semibold text-slate-900">Formula:</span> {scienceResult.MolecularFormula}</div>
                    <div><span className="font-semibold text-slate-900">Mol Weight:</span> {scienceResult.MolecularWeight} g/mol</div>
                    <div><span className="font-semibold text-slate-900">LogP:</span> {scienceResult.XLogP ?? 'N/A'}</div>
                    <div><span className="font-semibold text-slate-900">Complexity:</span> {scienceResult.Complexity}</div>
                  </div>
                  <div className="p-2 bg-slate-50 rounded-lg font-mono text-[10px] break-all">
                    <span className="font-sans font-bold text-slate-700 block mb-0.5">Canonical SMILES:</span>
                    {scienceResult.CanonicalSMILES}
                  </div>
                </div>
              )}

              {/* Food Science Inspection Report */}
              {scienceAnalysisText && (
                <div className="p-4 bg-white rounded-2xl border border-slate-200 shadow-xs space-y-2 text-xs leading-relaxed">
                  <h4 className="font-bold text-rose-900 flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>Food Quality & Safety Protocol Report</span>
                  </h4>
                  <div className="p-3 bg-slate-50 rounded-xl text-slate-800 whitespace-pre-wrap max-h-60 overflow-y-auto">
                    {scienceAnalysisText}
                  </div>
                </div>
              )}
            </div>
          )}
          </div>
        </div>
      )}
    </div>
  );

  return typeof document !== 'undefined' ? createPortal(overlayNode, document.body) : overlayNode;
};
