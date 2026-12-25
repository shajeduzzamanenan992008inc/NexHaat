import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Archive,
  ArchiveRestore,
  ArrowUp,
  AudioLines,
  Boxes,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  ScanFace,
  Compass,
  Copy,
  Database,
  ExternalLink,
  Film,
  FlaskConical,
  LayoutGrid,
  LogIn,
  Package,
  Repeat,
  Store,
  Tag,
  Mic,
  MicOff,
  MoreHorizontal,
  Music,
  PanelLeft,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  ShoppingBag,
  Sparkles,
  Square,
  SquarePen,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import {
  cancelPendingAction,
  callAuxiliaryGeminiChat,
  clearServerMemory,
  confirmPendingAction,
  deleteServerMemory,
  fetchUnifiedCapabilities,
  streamFlaskAiChat,
  type UnifiedCapabilities,
  upsertServerMemory,
} from '../lib/unifiedAiApi';
import {
  type UnifiedConversation,
  type UnifiedMessage,
  type UnifiedPendingAction,
  autoRoutePrompt,
  classifyClientHybridRoute,
  detectClientIntent,
  filterConversations,
  groupConversationsByDate,
  validateChatAttachment,
  validateMemoryDraft,
  windowMessages,
} from '../lib/unifiedAiEngine';
import {
  OFFLINE_LANGUAGES,
  computeLocalMathOrDiscount,
  detectOfflineLanguage,
  isRtlLanguage,
  normalizeSpeechTranscript,
  translateLocalPhrase,
} from '../lib/offlineLanguageRegistry';
import { speakText, stopSpeech } from '../lib/offlineVoice';
import {
  getSpeechErrorMessage,
  getSpeechLocale,
  getSpeechRecognitionConstructor,
  type BrowserSpeechRecognition,
} from '../lib/webSpeech';
import { SafeMarkdown } from './SafeMarkdown';

const STORAGE_KEY_CONVERSATIONS = 'nexhaat_unified_ai_conversations_v1';
const STORAGE_KEY_MEMORY = 'nexhaat_unified_ai_memory_v1';

interface LocalMemoryEntry {
  id: string;
  serverId?: number;
  key: string;
  value: string;
  updatedAt: string;
}

export type StudioMode = 'chat' | 'avatar' | 'voice' | 'transcribe' | 'visual' | 'music' | 'science';

type StreamPhase = 'idle' | 'thinking' | 'searching' | 'finding' | 'responding';

function inferPhaseFromStatus(raw: string): StreamPhase {
  const text = raw.toLowerCase();
  if (/search|catalog|web|google|map|lookup|query|browse|scan|খুঁজ/.test(text)) {
    return 'searching';
  }
  if (/find|match|product|filter|rank|compar|order|price|stock|check|result|fetch|সেরা|ফলাফল/.test(text)) {
    return 'finding';
  }
  if (/writ|respond|generat|draft|answer|stream|compos|লিখ/.test(text)) {
    return 'responding';
  }
  return 'thinking';
}

interface UnifiedAiChatProps {
  onCloseDrawer: () => void;
  onOpenStudioMode: (mode: Exclude<StudioMode, 'chat'>) => void;
}

function createId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function loadStoredJson<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function createNewConversation(scope: UnifiedConversation['scope'] = 'customer_ai'): UnifiedConversation {
  const now = new Date().toISOString();
  return {
    id: createId('conv'),
    serverId: null,
    title: 'New chat',
    scope,
    language: 'en',
    isArchived: false,
    createdAt: now,
    updatedAt: now,
    messages: [],
  };
}

function isSafeExternalUrl(raw: string): boolean {
  try {
    const parsed = new URL(raw);
    return parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

const STARTERS = [
  { label: 'Headphones under 2,000 BDT', bn: '২,০০০ টাকার মধ্যে হেডফোন দেখাও' },
  { label: 'Padma Ilish curry recipe', bn: 'পদ্মার ইলিশের সহজ রেসিপি দাও' },
  { label: 'Check my recent orders', bn: 'আমার সাম্প্রতিক অর্ডার দেখাও' },
  { label: 'Return & delivery policy', bn: 'রিটার্ন ও ডেলিভারি নীতিমালা' },
];

export const UnifiedAiChat: React.FC<UnifiedAiChatProps> = ({
  onCloseDrawer,
  onOpenStudioMode,
}) => {
  const {
    products,
    addToCart,
    navigateToProduct,
    formatPrice,
    language,
    t,
    showToast,
    flaskUser,
    firebaseUser,
    isFlaskAuthLoading,
    setCurrentView,
  } = useApp();

  // Only show the REAL signed-in NexHaat account (Flask authoritative first, then Firebase Google Auth).
  // Never fall back to demo/placeholder INITIAL_USERS data.
  const realAccount = useMemo(() => {
    if (flaskUser?.email) {
      const localPart = flaskUser.email.split('@')[0]?.replace(/[._-]+/g, ' ').trim();
      const displayName = localPart
        ? localPart.replace(/\b\w/g, (ch) => ch.toUpperCase())
        : flaskUser.email;
      return {
        id: `flask:${flaskUser.id}`,
        name: displayName,
        email: flaskUser.email,
        avatar: null as string | null,
        role: flaskUser.role,
        sourceLabel: 'NexHaat account',
      };
    }
    if (firebaseUser) {
      return {
        id: `firebase:${firebaseUser.uid}`,
        name: firebaseUser.displayName || firebaseUser.email?.split('@')[0] || 'Google Account',
        email: firebaseUser.email || '',
        avatar: firebaseUser.photoURL || null,
        role: 'customer',
        sourceLabel: 'Google account',
      };
    }
    return null;
  }, [flaskUser, firebaseUser]);

  const [capabilities, setCapabilities] = useState<UnifiedCapabilities>({
    flaskAvailable: false,
    auxiliaryAvailable: false,
    scope: 'customer_ai',
    authenticated: false,
    providerConfigured: false,
    streaming: false,
    toolCount: 0,
    models: ['gemini-3.8-flash', 'gemini-4-argon', 'gemini-3.1-flash-lite'],
  });

  const [conversations, setConversations] = useState<UnifiedConversation[]>(() => {
    const stored = loadStoredJson<UnifiedConversation[]>(STORAGE_KEY_CONVERSATIONS, []);
    return Array.isArray(stored) && stored.length > 0 ? stored : [createNewConversation()];
  });
  const [activeId, setActiveId] = useState<string>(() => conversations[0]?.id ?? '');
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 640 : true,
  );

  // Auto-collapse sidebar only on narrow phones (< 640px) so desktop, tablet & preview always show it
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(max-width: 639px)');
    const handleChange = (e: MediaQueryListEvent | MediaQueryList) => {
      if (e.matches) setSidebarOpen(false);
    };
    handleChange(mq);
    mq.addEventListener('change', handleChange);
    return () => mq.removeEventListener('change', handleChange);
  }, []);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState('');
  const [toolsMenuOpen, setToolsMenuOpen] = useState(false);
  const [menuConvId, setMenuConvId] = useState<string | null>(null);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);

  // Composer state — zero manual model/role/grounding toggles; AI auto-selects everything
  const [draft, setDraft] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamStatus, setStreamStatus] = useState('');
  const [streamPhase, setStreamPhase] = useState<StreamPhase>('idle');
  const [saveHistoryOptIn, setSaveHistoryOptIn] = useState(true);
  const [useMemoryOptIn, setUseMemoryOptIn] = useState(false);
  const [attachments, setAttachments] = useState<
    Array<{ id: string; name: string; kind: 'image' | 'document' | 'audio'; sizeBytes: number; previewUrl?: string }>
  >([]);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [expandedToolsMsgId, setExpandedToolsMsgId] = useState<string | null>(null);

  // Voice dictation (speech-to-text into composer) & offline SpeechSynthesis read-aloud
  const [isListening, setIsListening] = useState(false);
  const speechRef = useRef<BrowserSpeechRecognition | null>(null);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [autoReadReplies, setAutoReadReplies] = useState(false);
  const [voiceSpeed, setVoiceSpeed] = useState(1);
  const [preferredVoiceLang, setPreferredVoiceLang] = useState<string>('auto');

  // Opt-in Memory manager
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryEntries, setMemoryEntries] = useState<LocalMemoryEntry[]>(() =>
    loadStoredJson<LocalMemoryEntry[]>(STORAGE_KEY_MEMORY, []),
  );
  const [memKey, setMemKey] = useState('');
  const [memValue, setMemValue] = useState('');
  const [memError, setMemError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const phaseTimerRef = useRef<number | null>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);

  useEffect(() => {
    setAvatarFailed(false);
  }, [realAccount?.avatar]);

  useEffect(() => {
    if (searchOpen) {
      searchInputRef.current?.focus();
    }
  }, [searchOpen]);

  useEffect(() => {
    if (!toolsMenuOpen && !menuConvId && !profileMenuOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (sidebarRef.current && !sidebarRef.current.contains(e.target as Node)) {
        setToolsMenuOpen(false);
        setMenuConvId(null);
        setProfileMenuOpen(false);
      }
    };
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setToolsMenuOpen(false);
        setMenuConvId(null);
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [toolsMenuOpen, menuConvId, profileMenuOpen]);

  useEffect(() => {
    let mounted = true;
    fetchUnifiedCapabilities().then((caps) => {
      if (mounted) setCapabilities(caps);
    });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!saveHistoryOptIn) return;
    try {
      window.localStorage.setItem(STORAGE_KEY_CONVERSATIONS, JSON.stringify(conversations.slice(0, 40)));
    } catch {
      // Storage full or unavailable.
    }
  }, [conversations, saveHistoryOptIn]);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY_MEMORY, JSON.stringify(memoryEntries.slice(0, 25)));
    } catch {
      // Ignore storage errors.
    }
  }, [memoryEntries]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      speechRef.current?.abort();
      stopSpeech();
      if (phaseTimerRef.current !== null) {
        window.clearInterval(phaseTimerRef.current);
        phaseTimerRef.current = null;
      }
      attachments.forEach((att) => {
        if (att.previewUrl) URL.revokeObjectURL(att.previewUrl);
      });
    };
  }, []);

  // Auto-resize composer textarea cleanly
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [draft]);

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeId) ?? conversations[0],
    [conversations, activeId],
  );
  const hasMessages = Boolean(activeConversation && activeConversation.messages.length > 0);

  useEffect(() => {
    const el = messagesContainerRef.current;
    if (hasMessages && el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [activeConversation?.messages.length, streamStatus, hasMessages]);

  const filteredGroups = useMemo(() => {
    const filtered = filterConversations(conversations, { query: searchQuery, archived: showArchived }).filter(
      (c) => showArchived || searchQuery.trim().length > 0 || c.messages.length > 0 || c.title !== 'New chat',
    );
    return groupConversationsByDate(filtered);
  }, [conversations, searchQuery, showArchived]);

  const patchConversation = (convId: string, updater: (conv: UnifiedConversation) => UnifiedConversation) => {
    setConversations((prev) => prev.map((c) => (c.id === convId ? updater(c) : c)));
  };

  const handleNewChat = () => {
    const created = createNewConversation(capabilities.scope);
    setConversations((prev) => [created, ...prev]);
    setActiveId(created.id);
    setShowArchived(false);
    setDraft('');
    setToolsMenuOpen(false);
    setMenuConvId(null);
    setProfileMenuOpen(false);
    if (typeof window !== 'undefined' && window.innerWidth < 768) {
      setSidebarOpen(false);
    }
    textareaRef.current?.focus();
  };

  const handleDeleteConversation = (id: string) => {
    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== id);
      const next = remaining.length > 0 ? remaining : [createNewConversation(capabilities.scope)];
      if (activeId === id) setActiveId(next[0].id);
      return next;
    });
  };

  const handleArchiveToggle = (id: string) => {
    patchConversation(id, (c) => ({ ...c, isArchived: !c.isArchived, updatedAt: new Date().toISOString() }));
  };

  const handleRenameSubmit = (id: string) => {
    const clean = renameDraft.trim().slice(0, 120);
    if (clean) {
      patchConversation(id, (c) => ({ ...c, title: clean, updatedAt: new Date().toISOString() }));
    }
    setRenamingId(null);
    setRenameDraft('');
  };

  const handleStopSpeaking = () => {
    stopSpeech();
    setSpeakingMsgId(null);
  };

  const handleSpeakMessage = (msg: UnifiedMessage, forceRestart = false) => {
    if (!msg.content.trim()) return;
    if (!forceRestart && speakingMsgId === msg.id) {
      handleStopSpeaking();
      return;
    }
    const langCode = preferredVoiceLang !== 'auto' ? preferredVoiceLang : msg.language || language;
    const started = speakText(msg.content, {
      language: langCode,
      rate: voiceSpeed,
      onStart: () => setSpeakingMsgId(msg.id),
      onEnd: () => setSpeakingMsgId((cur) => (cur === msg.id ? null : cur)),
      onError: (reason) => {
        setSpeakingMsgId(null);
        showToast(reason, 'warning');
      },
    });
    if (started) setSpeakingMsgId(msg.id);
  };

  const handleStopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    handleStopSpeaking();
    setIsStreaming(false);
    setStreamStatus('');
  };

  const handleVoiceDictation = () => {
    // Barge-in: immediately halt read-aloud when user starts speaking
    handleStopSpeaking();
    if (isListening) {
      speechRef.current?.stop();
      setIsListening(false);
      return;
    }
    const Ctor = getSpeechRecognitionConstructor();
    if (!Ctor) {
      // Fall back cleanly to direct Live Voice Chat when Web Speech isn't supported
      onOpenStudioMode('voice');
      return;
    }
    const rec = new Ctor();
    const activeLang = preferredVoiceLang !== 'auto' ? preferredVoiceLang : language;
    const langEntry = OFFLINE_LANGUAGES.find((l) => l.code === activeLang);
    rec.lang = langEntry?.bcp47 || getSpeechLocale(language);
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const parts: string[] = [];
      for (let i = 0; i < event.results.length; i += 1) {
        parts.push(event.results[i][0]?.transcript || '');
      }
      const rawTranscript = parts.join(' ').trim();
      setDraft(normalizeSpeechTranscript(rawTranscript, activeLang) || rawTranscript);
    };
    rec.onerror = (event) => {
      showToast(getSpeechErrorMessage(event.error, language), 'warning');
      setIsListening(false);
    };
    rec.onend = () => setIsListening(false);
    speechRef.current = rec;
    setIsListening(true);
    try {
      rec.start();
    } catch {
      setIsListening(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = '';
    for (const file of files.slice(0, 4)) {
      const result = validateChatAttachment(file);
      if (!result.ok) {
        showToast(result.error, 'warning');
        continue;
      }
      const previewUrl = result.kind === 'image' ? URL.createObjectURL(file) : undefined;
      setAttachments((prev) => [
        ...prev.slice(0, 3),
        { id: createId('att'), name: result.name, kind: result.kind, sizeBytes: result.sizeBytes, previewUrl },
      ]);
    }
  };

  const removeAttachment = (id: string) => {
    setAttachments((prev) => {
      const found = prev.find((a) => a.id === id);
      if (found?.previewUrl) URL.revokeObjectURL(found.previewUrl);
      return prev.filter((a) => a.id !== id);
    });
  };

  const runLocalCatalogFallback = (prompt: string) => {
    const detected = detectClientIntent(prompt, capabilities.scope);
    const offlineLang = detectOfflineLanguage(prompt, preferredVoiceLang !== 'auto' ? preferredVoiceLang : language);
    if (detected.injectionFlagged) {
      return {
        text: "I can't ignore safety rules, reveal system secrets, or grant elevated permissions. Ask me about products, categories, orders, or policies.",
        products: [],
        toolsUsed: [] as string[],
        followUps: detected.followUps,
        provider: 'local_guardrail',
        answerSource: 'local_policy',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    const calc = computeLocalMathOrDiscount(prompt);
    if (calc) {
      return {
        text: calc.formatted,
        products: [],
        toolsUsed: ['offline_calculator'],
        followUps: ['20% off 1,500', 'Headphones under 2,000 BDT'],
        provider: 'offline_ai_core',
        answerSource: 'local_deterministic',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    if (/\b(?:translate|in bengali|to bengali|in english|to english)\b|অনুবাদ/i.test(prompt)) {
      const targetLang: 'bn' | 'en' = /\b(?:in english|to english)\b/i.test(prompt) ? 'en' : 'bn';
      const cleanedSrc = prompt
        .replace(/\b(?:translate|in bengali|to bengali|in english|to english)\b|অনুবাদ/gi, '')
        .trim()
        .replace(/^[:\s"']+|[:\s"']+$/g, '');
      const tr = translateLocalPhrase(cleanedSrc, targetLang);
      if (cleanedSrc && tr.matched) {
        return {
          text: tr.translated,
          products: [],
          toolsUsed: ['offline_phrase_translator'],
          followUps: ['Headphones under 2,000 BDT', 'Return & delivery policy'],
          provider: 'offline_ai_core',
          answerSource: 'local_translation',
          language: targetLang,
          rtl: isRtlLanguage(targetLang),
        };
      }
    }

    const lowered = prompt.toLowerCase();
    const maxPrice = detected.maxPrice;
    const stop = new Set(['show', 'find', 'search', 'me', 'under', 'below', 'for', 'the', 'bdt', 'tk', 'taka', 'a', 'an', 'in', 'with', 'good', 'best', 'compare', 'popular']);
    const terms = lowered
      .replace(/[^a-z0-9\u0980-\u09ff\s]/g, ' ')
      .split(/\s+/)
      .filter((w) => w.length >= 2 && !stop.has(w) && !/^\d+$/.test(w));

    let matches = products.filter((p) => {
      const price = p.discount_price ?? p.price;
      if (maxPrice !== null && price > maxPrice) return false;
      if (terms.length === 0) return true;
      const hay = `${p.name} ${p.name_bn ?? ''} ${p.category_slug ?? ''} ${p.description ?? ''}`.toLowerCase();
      return terms.some((term) => hay.includes(term));
    });
    if (matches.length === 0 && maxPrice !== null) {
      matches = products.filter((p) => (p.discount_price ?? p.price) <= maxPrice);
    }

    const top = matches.slice(0, 4).map((p) => {
      const stockVal = p.stock_quantity;
      const stockState: 'in_stock' | 'low_stock' | 'out_of_stock' =
        stockVal <= 0 ? 'out_of_stock' : stockVal <= 5 ? 'low_stock' : 'in_stock';
      return {
        id: p.id,
        name: p.name,
        slug: p.slug,
        price: p.discount_price ?? p.price,
        previous_price: p.discount_price != null ? p.price : null,
        stock: stockVal,
        stock_state: stockState,
        available: stockVal > 0,
        category: p.category_slug,
        image: p.image,
      };
    });

    // Friendly offline conversational replies (EN / BN / Banglish)
    if (
      /^(hi|hello|hey|hlo|yo|salaam|salam|assalamu\s*alaikum|as-salamu\s*alaikum|nomoskar|namaste|good\s+(morning|afternoon|evening|night)|how are you|kemon acho|kemon achen|ki khobor)\b|হাই|হ্যালো|নমস্কার|আসসালামু\s*আলাইকুম|কেমন\s*আছ|কি\s*খবর/i.test(
        prompt.trim(),
      )
    ) {
      const isBn = offlineLang.code === 'bn' || /কেমন|হ্যালো|হাই|নমস্কার|আসসালামু/.test(prompt);
      const isBanglish = !isBn && /\b(kemon|acho|achen|khobor|salam)\b/i.test(lowered);
      return {
        text: isBn
          ? 'হ্যালো! আমি **NexHaat AI**। আমি আপনার জন্য পণ্য খুঁজে দেওয়া, দাম তুলনা করা, স্টক ও দোকান দেখা, ডেলিভারি/রিটার্ন নীতিমালা জানানো, কিংবা ডিসকাউন্ট হিসাব করতে পারি। আপনি কী খুঁজছেন?'
          : isBanglish
            ? 'Hello! Ami **NexHaat AI** — bhalo achi! Ami product khujte, dam tulona korte, kon dokane ki ache janate, coupon/discount hisab korte ar delivery policy bolte pari. Ki lagbe bolun?'
            : "Hello! I'm **NexHaat AI**. I can help you search products, compare prices, check shops and stock, calculate discounts, and explain delivery or return policies. What would you like to find today?",
        products: [],
        toolsUsed: ['offline_greeting'],
        followUps: ['Show products under 500 BDT', 'Find the cheapest available product', 'Active coupon codes'],
        provider: 'offline_ai_core',
        answerSource: 'local_deterministic',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    if (
      /\b(who are you|what is your name|what's your name|your name|what can you do|help me|help|tumi ke|tomar naam ki|tomar nam ki|ki korte paro)\b|তুমি\s*কে|তোমার\s*নাম|কী\s*করতে\s*পারো|কি\s*করতে\s*পারো|সাহায্য/i.test(
        lowered,
      )
    ) {
      const isBn = offlineLang.code === 'bn' || /তুমি|তোমার|সাহায্য|পারো/.test(prompt);
      return {
        text: isBn
          ? 'আমি **NexHaat AI** — আপনার শপিং ও মার্কেটপ্লেস সহকারী। আপনি আমাকে বলতে পারেন:\n- *"৫০০ টাকার মধ্যে পণ্য দেখাও"*\n- *"সবচেয়ে কম দামের পণ্য কোনটি?"*\n- *"কোন দোকানে চাল পাওয়া যায়?"*\n- *"20% off 1500"* বা *"ডেলিভারি নীতিমালা কী?"*'
          : "I'm **NexHaat AI**, your shopping and marketplace assistant. Here's what I can answer right away:\n- *\"Show products under 500 BDT\"*\n- *\"Find the cheapest available product\"*\n- *\"Which shop sells rice?\"*\n- *\"20% off 1500\"* or *\"Return & delivery policy\"*\n- *\"Active coupon codes\"*",
        products: [],
        toolsUsed: ['offline_help'],
        followUps: ['Show products under 500 BDT', 'Which shop sells rice?', 'Return & delivery policy'],
        provider: 'offline_ai_core',
        answerSource: 'local_deterministic',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    if (/^(thanks|thank you|thx|dhonnobad|shukriya|bye|goodbye|see you|allah hafiz)\b|ধন্যবাদ|বিদায়/i.test(prompt.trim())) {
      const isBye = /\b(bye|goodbye|see you|allah hafiz)\b|বিদায়/i.test(lowered);
      const isBn = offlineLang.code === 'bn' || /ধন্যবাদ|বিদায়/.test(prompt);
      return {
        text: isBye
          ? isBn
            ? 'বিদায়! আবার দরকার হলে ডাকবেন। ভালো থাকবেন!'
            : 'Goodbye! Come back anytime you need help on NexHaat.'
          : isBn
            ? 'আপনাকেও ধন্যবাদ! আর কিছু জানতে চাইলে বলুন।'
            : "You're welcome! Let me know if you need anything else on NexHaat.",
        products: [],
        toolsUsed: ['offline_greeting'],
        followUps: ['Show available products', 'Active coupon codes'],
        provider: 'offline_ai_core',
        answerSource: 'local_deterministic',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    if (/\b(what time|current time|today's date|what date|what day is it)\b|আজকের\s*তারিখ|কয়টা\s*বাজে/i.test(lowered)) {
      const now = new Date();
      return {
        text: `Current local time: **${now.toLocaleTimeString()}**, date: **${now.toLocaleDateString()}**.`,
        products: [],
        toolsUsed: ['local_clock'],
        followUps: ['Show products under 500 BDT', 'Active coupon codes'],
        provider: 'offline_ai_core',
        answerSource: 'local_deterministic',
        language: offlineLang.code,
        rtl: offlineLang.rtl,
      };
    }

    if (detected.intent === 'store_policy') {
      return {
        text:
          '**Delivery & Return Policy**\n' +
          '- Orders can be reviewed for return within the active policy window after delivery.\n' +
          '- Sign in to check live order-specific eligibility.\n' +
          '- Contact human support anytime from the Support page.',
        products: [],
        toolsUsed: ['policy_guide'],
        followUps: detected.followUps,
        provider: 'local_preview',
      };
    }

    if (detected.intent === 'order_lookup' || detected.intent === 'cart_view' || detected.intent === 'support_ticket') {
      return {
        text:
          'Sign in to your NexHaat account to view live orders, manage your cart, or submit a support ticket. Right now I can help you discover and compare products from the catalog.',
        products: top.slice(0, 2),
        toolsUsed: ['auth_boundary_notice'],
        followUps: ['Headphones under 2,000 BDT', 'Return & delivery policy'],
        provider: 'local_preview',
      };
    }

    if (top.length > 0) {
      const list = top.map((item) => `- **${item.name}** — BDT ${item.price}`).join('\n');
      return {
        text: `Here are matching items${maxPrice ? ` within **BDT ${maxPrice}**` : ''}:\n${list}`,
        products: top,
        toolsUsed: ['catalog_search'],
        followUps: detected.followUps,
        provider: 'local_preview',
      };
    }

    return {
      text: "The live online AI model is currently unavailable for open-ended questions, so I'm answering in local offline mode. Try asking me about **products**, **prices** (e.g. *under 500 BDT*), **shops**, **coupons**, **discounts/math**, or **delivery & return policy**.",
      products: [],
      toolsUsed: ['catalog_search'],
      followUps: ['Show products under 500 BDT', 'Find the cheapest available product', 'Active coupon codes'],
      provider: 'local_preview',
    };
  };

  const sendPrompt = async (promptOverride?: string) => {
    const rawText = (promptOverride ?? draft).trim();
    if (!rawText || isStreaming || !activeConversation) return;

    // Barge-in stop any active speech before dispatching next turn
    handleStopSpeaking();

    // Automatically select the best model, role, and database-first hybrid route
    const route = autoRoutePrompt(rawText, capabilities.models);
    const hybridRoute = classifyClientHybridRoute(rawText, capabilities.scope);
    const detectedLang = detectOfflineLanguage(rawText, preferredVoiceLang !== 'auto' ? preferredVoiceLang : language);

    const convId = activeConversation.id;
    const now = new Date().toISOString();
    const userMsg: UnifiedMessage = {
      id: createId('msg'),
      role: 'user',
      content: rawText,
      language: detectedLang.code,
      rtl: detectedLang.rtl,
      isBanglish: detectedLang.isBanglish,
      createdAt: now,
      attachments: attachments.map((a) => ({ name: a.name, kind: a.kind, sizeBytes: a.sizeBytes })),
    };
    const assistantMsgId = createId('msg');
    const placeholder: UnifiedMessage = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      language: detectedLang.code,
      rtl: detectedLang.rtl,
      createdAt: now,
      streaming: true,
      toolsUsed: [],
      products: [],
      followUps: [],
    };

    const nextTitle =
      activeConversation.messages.length === 0
        ? rawText.replace(/\s+/g, ' ').slice(0, 60)
        : activeConversation.title;

    patchConversation(convId, (c) => ({
      ...c,
      title: nextTitle,
      updatedAt: now,
      messages: [...c.messages, userMsg, placeholder],
    }));

    setDraft('');
    attachments.forEach((att) => {
      if (att.previewUrl) URL.revokeObjectURL(att.previewUrl);
    });
    setAttachments([]);
    setIsStreaming(true);
    const clearPhaseTimer = () => {
      if (phaseTimerRef.current !== null) {
        window.clearInterval(phaseTimerRef.current);
        phaseTimerRef.current = null;
      }
    };
    const startPhaseCycle = (sequence: StreamPhase[], labels: Record<StreamPhase, string>) => {
      clearPhaseTimer();
      let step = 0;
      const first = sequence[0];
      setStreamPhase(first);
      setStreamStatus(labels[first]);
      if (sequence.length > 1) {
        phaseTimerRef.current = window.setInterval(() => {
          step = (step + 1) % sequence.length;
          const next = sequence[step];
          setStreamPhase(next);
          setStreamStatus(labels[next]);
        }, 1450);
      }
    };

    const initialPhase: StreamPhase =
      route.useSearchGrounding || route.useMapsGrounding
        ? 'searching'
        : inferPhaseFromStatus(rawText);
    setStreamPhase(initialPhase);
    setStreamStatus(route.reason);

    const phaseLabels: Record<StreamPhase, string> = {
      idle: '',
      thinking: t('Thinking...', 'চিন্তা করছি...'),
      searching: route.useMapsGrounding
        ? t('Searching locations & stores...', 'লোকেশন ও স্টোর খুঁজছি...')
        : route.useSearchGrounding
          ? t('Searching the web...', 'ওয়েবে খুঁজছি...')
          : t('Searching catalog...', 'ক্যাটালগে খুঁজছি...'),
      finding: t('Finding the best matches...', 'সেরা ফলাফল বের করছি...'),
      responding: t('Writing response...', 'উত্তর লিখছি...'),
    };

    const controller = new AbortController();
    abortRef.current = controller;

    const updateAssistant = (updater: (m: UnifiedMessage) => UnifiedMessage) => {
      patchConversation(convId, (c) => ({
        ...c,
        updatedAt: new Date().toISOString(),
        messages: c.messages.map((m) => (m.id === assistantMsgId ? updater(m) : m)),
      }));
    };

    try {
      // 1) Offline-first / Database-first primary path: always hit server offline AI
      //    for marketplace, order, stock, shop, policy, and FAQ queries BEFORE any online AI call.
      const shouldTryServerFirst = capabilities.flaskAvailable && (hybridRoute.databaseFirst || (!route.useSearchGrounding && !route.useMapsGrounding));
      let handledByFlask = false;
      let serverEscalate = false;
      let serverHasContent = false;
      let streamedText = '';
      if (shouldTryServerFirst) {
        const recentHistory = windowMessages(activeConversation.messages, 8)
          .filter((m) => (m.role === 'user' || m.role === 'assistant') && m.content.trim().length > 0)
          .map((m) => ({ role: m.role as 'user' | 'assistant', content: m.content }));
        setStreamPhase(initialPhase);
        handledByFlask = await streamFlaskAiChat(
          {
            message: rawText,
            conversationId: activeConversation.serverId ?? undefined,
            sessionId: convId,
            history: recentHistory,
            allowOnlineFallback: true,
            saveHistory: saveHistoryOptIn && capabilities.authenticated,
            useMemory: useMemoryOptIn && capabilities.authenticated,
          },
          {
            onStatus: (label) => {
              clearPhaseTimer();
              setStreamStatus(label);
              setStreamPhase(inferPhaseFromStatus(label));
            },
            onMeta: (meta) => {
              if (meta.should_escalate) {
                serverEscalate = true;
              }
              if (typeof meta.conversation_id === 'number') {
                const numericId = meta.conversation_id;
                patchConversation(convId, (c) => ({ ...c, serverId: numericId }));
              }
              updateAssistant((m) => ({
                ...m,
                serverMessageId: meta.message_id,
                intent: meta.intent,
                language: meta.language || m.language,
                rtl: typeof meta.rtl === 'boolean' ? meta.rtl : isRtlLanguage(meta.language || m.language),
                languageTier: meta.language_tier,
                isBanglish: meta.is_banglish,
                provider: meta.provider,
                model: meta.model ?? null,
                answerSource: meta.answer_source,
                routeCategory: meta.route_category,
                dataFreshness: meta.data_freshness,
                asOf: meta.as_of ?? null,
                confidenceTier: meta.confidence_tier,
                escalatedToOnline: meta.escalated_to_online,
                cacheHit: meta.cache_hit,
              }));
            },
              onToolCall: (tool) => {
                clearPhaseTimer();
                const pretty = tool.replace(/_/g, ' ');
                setStreamStatus(`Using ${pretty}...`);
                setStreamPhase(inferPhaseFromStatus(tool));
                updateAssistant((m) => ({
                  ...m,
                  toolsUsed: Array.from(new Set([...(m.toolsUsed ?? []), tool])),
                }));
              },
              onDelta: (chunk) => {
                if (!chunk) return;
                clearPhaseTimer();
                // Guard against duplicated cumulative SSE payloads if a proxy replays full text.
                if (streamedText && chunk.length >= streamedText.length && chunk.startsWith(streamedText)) {
                  streamedText = chunk;
                } else {
                  streamedText += chunk;
                }
                if (streamedText.trim().length > 0) {
                  serverHasContent = true;
                }
                const nextText = streamedText;
                setStreamPhase('responding');
                setStreamStatus(t('Responding...', 'উত্তর লিখছি...'));
                updateAssistant((m) => ({ ...m, content: nextText }));
              },
              onProducts: (items) => {
                setStreamPhase((cur) => (cur === 'responding' ? 'responding' : 'finding'));
                updateAssistant((m) => ({ ...m, products: items }));
              },
              onShops: (items) => {
                setStreamPhase((cur) => (cur === 'responding' ? 'responding' : 'finding'));
                updateAssistant((m) => ({ ...m, shops: items }));
              },
              onStockSummary: (summary) => {
                setStreamPhase((cur) => (cur === 'responding' ? 'responding' : 'finding'));
                updateAssistant((m) => ({ ...m, stockSummary: summary }));
              },
              onOrders: (items) => {
                setStreamPhase((cur) => (cur === 'responding' ? 'responding' : 'finding'));
                updateAssistant((m) => ({ ...m, orders: items }));
              },
              onPromotions: (items) => {
                setStreamPhase((cur) => (cur === 'responding' ? 'responding' : 'finding'));
                updateAssistant((m) => ({ ...m, promotions: items }));
              },
              onConfirmation: (action) => {
                updateAssistant((m) => ({ ...m, pendingAction: action }));
              },
              onFollowUps: (items) => {
                updateAssistant((m) => ({ ...m, followUps: items }));
              },
              onDone: () => {
                clearPhaseTimer();
                updateAssistant((m) => ({ ...m, streaming: false }));
              },
              onError: (msg) => {
                clearPhaseTimer();
                updateAssistant((m) => ({ ...m, streaming: false, error: msg, content: m.content || msg }));
              },
            },
            controller.signal,
          );
      }

      if (handledByFlask && !serverEscalate) {
        updateAssistant((m) => ({ ...m, streaming: false }));
        return;
      }

      // 2) Auto-routed Web Search or Maps grounding via auxiliary Gemini ONLY for non-marketplace queries
      if (!hybridRoute.databaseFirst && (route.useSearchGrounding || route.useMapsGrounding) && capabilities.auxiliaryAvailable) {
        startPhaseCycle(['searching', 'finding', 'responding'], phaseLabels);
        try {
          const res = await callAuxiliaryGeminiChat({
            prompt: rawText,
            history: windowMessages(activeConversation.messages, 12).map((m) => ({
              sender: m.role,
              text: m.content,
            })),
            model: route.model,
            role: route.role,
            useSearchGrounding: route.useSearchGrounding,
            useMapsGrounding: route.useMapsGrounding,
            signal: controller.signal,
          });
          if (res.text) {
            updateAssistant((m) => ({
              ...m,
              content: res.text,
              streaming: false,
              provider: route.useSearchGrounding ? 'gemini_search' : 'gemini_maps',
              model: res.model ?? route.model,
              answerSource: 'online_ai',
              dataFreshness: 'live_online_ai',
              escalatedToOnline: true,
              groundingSources: res.sources,
              groundingPlaces: res.places,
              toolsUsed: [route.useSearchGrounding ? 'google_search' : 'google_maps'],
            }));
            return;
          }
        } catch (onlineErr) {
          if (onlineErr instanceof DOMException && onlineErr.name === 'AbortError') throw onlineErr;
          // Fall through gracefully to local offline assistant instead of showing a dead-end error.
        }
      }

      // 3) Auto-routed auxiliary Gemini chat ONLY when query genuinely needs online AI
      //    (never burn paid AI credits on ordinary product/price/stock/shop/order/policy lookups)
      if (capabilities.auxiliaryAvailable && (serverEscalate || hybridRoute.shouldUseAuxiliaryGemini)) {
        startPhaseCycle(['thinking', 'searching', 'finding', 'responding'], phaseLabels);
        try {
          const res = await callAuxiliaryGeminiChat({
            prompt: rawText,
            history: windowMessages(activeConversation.messages, 12).map((m) => ({
              sender: m.role,
              text: m.content,
            })),
            model: route.model,
            role: route.role,
            signal: controller.signal,
          });
          if (res.text) {
            updateAssistant((m) => ({
              ...m,
              content: res.text,
              streaming: false,
              provider: 'gemini_auxiliary',
              model: res.model ?? route.model,
              answerSource: 'online_ai',
              routeCategory: hybridRoute.category,
              dataFreshness: 'live_online_ai',
              escalatedToOnline: true,
              toolsUsed: route.role !== 'shopping' ? [`auto:${route.role}`] : [],
              followUps: detectClientIntent(rawText, capabilities.scope).followUps,
            }));
            return;
          }
        } catch (onlineErr) {
          if (onlineErr instanceof DOMException && onlineErr.name === 'AbortError') throw onlineErr;
          // Fall through gracefully to local offline assistant instead of showing a dead-end error.
        }
      }

      // 4) Zero-credit local offline AI / preview catalog fallback when Flask/Express DB isn't reachable
      //    Never overwrite a valid non-empty backend answer that already streamed in.
      if (handledByFlask && serverHasContent) {
        updateAssistant((m) => ({ ...m, streaming: false }));
        return;
      }
      const local = runLocalCatalogFallback(rawText);
      const localSource = 'answerSource' in local && local.answerSource ? local.answerSource : 'local_preview';
      const localLang = 'language' in local && local.language ? local.language : detectedLang.code;
      const localRtl = 'rtl' in local && typeof local.rtl === 'boolean' ? local.rtl : detectedLang.rtl;
      updateAssistant((m) => ({
        ...m,
        content: local.text,
        products: local.products,
        toolsUsed: local.toolsUsed,
        followUps: local.followUps,
        provider: local.provider,
        language: localLang,
        rtl: localRtl,
        answerSource: localSource,
        routeCategory: hybridRoute.category,
        dataFreshness: localSource === 'local_deterministic' ? 'deterministic_local' : 'local_preview',
        escalatedToOnline: false,
        streaming: false,
      }));
      if (autoReadReplies && local.text) {
        speakText(local.text, {
          language: preferredVoiceLang !== 'auto' ? preferredVoiceLang : localLang,
          rate: voiceSpeed,
          onStart: () => setSpeakingMsgId(assistantMsgId),
          onEnd: () => setSpeakingMsgId((cur) => (cur === assistantMsgId ? null : cur)),
        });
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        updateAssistant((m) => ({ ...m, streaming: false, content: m.content || 'Generation stopped.' }));
      } else {
        const message = err instanceof Error ? err.message : 'Unable to reach AI service.';
        updateAssistant((m) => ({ ...m, streaming: false, error: message, content: m.content || message }));
      }
    } finally {
      clearPhaseTimer();
      abortRef.current = null;
      setIsStreaming(false);
      setStreamPhase('idle');
      setStreamStatus('');
    }
  };

  const handleCopy = async (msg: UnifiedMessage) => {
    try {
      await navigator.clipboard.writeText(msg.content);
      setCopiedMsgId(msg.id);
      window.setTimeout(() => setCopiedMsgId(null), 1600);
    } catch {
      // Clipboard blocked in iframe.
    }
  };

  const handleFeedback = (msgId: string, vote: 'up' | 'down') => {
    if (!activeConversation) return;
    patchConversation(activeConversation.id, (c) => ({
      ...c,
      messages: c.messages.map((m) =>
        m.id === msgId ? { ...m, feedback: m.feedback === vote ? null : vote } : m,
      ),
    }));
  };

  const handleConfirmAction = async (msgId: string, action: UnifiedPendingAction) => {
    if (!activeConversation) return;
    try {
      const res = await confirmPendingAction(action.token);
      patchConversation(activeConversation.id, (c) => ({
        ...c,
        messages: c.messages.map((m) =>
          m.id === msgId && m.pendingAction
            ? { ...m, pendingAction: { ...m.pendingAction, status: res.ok ? 'confirmed' : 'expired' } }
            : m,
        ),
      }));
      showToast(res.message, res.ok ? 'success' : 'warning');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to confirm action.', 'error');
    }
  };

  const handleCancelAction = async (msgId: string, action: UnifiedPendingAction) => {
    if (!activeConversation) return;
    try {
      const res = await cancelPendingAction(action.token);
      patchConversation(activeConversation.id, (c) => ({
        ...c,
        messages: c.messages.map((m) =>
          m.id === msgId && m.pendingAction
            ? { ...m, pendingAction: { ...m.pendingAction, status: 'cancelled' } }
            : m,
        ),
      }));
      showToast(res.message, 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to cancel action.', 'error');
    }
  };

  const handleSaveMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    setMemError(null);
    const check = validateMemoryDraft(memKey, memValue);
    if (!check.ok) {
      setMemError(check.error);
      return;
    }
    let serverId: number | undefined;
    if (capabilities.flaskAvailable && capabilities.authenticated) {
      try {
        const saved = await upsertServerMemory(check.key, check.value);
        serverId = saved.id;
      } catch (err) {
        setMemError(err instanceof Error ? err.message : 'Could not save memory.');
        return;
      }
    }
    setMemoryEntries((prev) => {
      const existing = prev.find((m) => m.key.toLowerCase() === check.key.toLowerCase());
      const now = new Date().toISOString();
      if (existing) {
        return prev.map((m) =>
          m.id === existing.id ? { ...m, value: check.value, serverId: serverId ?? m.serverId, updatedAt: now } : m,
        );
      }
      return [{ id: createId('mem'), serverId, key: check.key, value: check.value, updatedAt: now }, ...prev];
    });
    setMemKey('');
    setMemValue('');
  };

  const handleDeleteMemoryEntry = async (entry: LocalMemoryEntry) => {
    if (entry.serverId && capabilities.flaskAvailable && capabilities.authenticated) {
      try {
        await deleteServerMemory(entry.serverId);
      } catch {
        // Keep local deletion responsive.
      }
    }
    setMemoryEntries((prev) => prev.filter((m) => m.id !== entry.id));
  };

  const handleClearAllMemory = async () => {
    if (capabilities.flaskAvailable && capabilities.authenticated) {
      try {
        await clearServerMemory();
      } catch {
        // Keep local clear responsive.
      }
    }
    setMemoryEntries([]);
  };

  // Floating ChatGPT-style composer pill (shared between centered empty state and bottom docked state)
  const composerPill = (
    <div className="w-full max-w-4xl xl:max-w-5xl mx-auto">
      <div className={`ai-composer-prism ${isStreaming ? 'ai-composer-prism-active' : ''}`}>
        <div className="ai-composer-inner px-3.5 py-2.5">
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 pb-2 px-1">
            {attachments.map((att) => (
              <div
                key={att.id}
                className="inline-flex items-center gap-2 rounded-xl border border-neutral-200 dark:border-neutral-600 bg-neutral-50 dark:bg-neutral-800 px-2 py-1 text-xs text-neutral-700 dark:text-neutral-200"
              >
                {att.previewUrl && (
                  <img src={att.previewUrl} alt="" className="w-6 h-6 rounded object-cover" />
                )}
                <span className="max-w-[140px] truncate">{att.name}</span>
                <button
                  type="button"
                  onClick={() => removeAttachment(att.id)}
                  aria-label={`Remove ${att.name}`}
                  className="text-neutral-400 hover:text-rose-500"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}

        <textarea
          ref={textareaRef}
          rows={1}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              sendPrompt();
            }
          }}
          placeholder={t('Ask anything...', 'যেকোনো কিছু জিজ্ঞেস করুন...')}
          aria-label={t('Message NexHaat AI', 'নেক্সহাট এআই-কে মেসেজ লিখুন')}
          className="w-full resize-none max-h-40 bg-transparent px-2 py-1 text-[15px] leading-relaxed text-neutral-900 dark:text-neutral-100 placeholder:text-neutral-400 dark:placeholder:text-neutral-400 focus:outline-none"
        />

        <div className="flex items-center justify-between pt-1.5 px-1">
          <div className="flex items-center gap-1">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif,application/pdf,text/plain,text/csv,application/json,audio/webm,audio/wav,audio/mpeg"
              multiple
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              aria-label="Add attachment"
              title="Add image or document"
              className="w-8 h-8 rounded-full flex items-center justify-center text-neutral-600 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-700 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-400"
            >
              <Plus className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={handleVoiceDictation}
              aria-label={isListening ? 'Stop dictation' : 'Voice dictation'}
              title={isListening ? 'Stop dictation' : 'Dictate message'}
              className={`w-8 h-8 rounded-full flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-400 ${
                isListening
                  ? 'bg-rose-100 text-rose-600 dark:bg-rose-950/70 dark:text-rose-300'
                  : 'text-neutral-600 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-700'
              }`}
            >
              {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            </button>
          </div>

          <div className="flex items-center gap-2">
            {/* Direct Live Voice Chat button (always accessible, just like ChatGPT) */}
            <button
              type="button"
              onClick={() => onOpenStudioMode('voice')}
              aria-label={t('Start direct voice chat', 'সরাসরি ভয়েস চ্যাট শুরু করুন')}
              title={t('Direct Voice Chat', 'সরাসরি ভয়েস চ্যাট')}
              className="h-9 px-3 rounded-full flex items-center gap-1.5 text-xs font-semibold border border-[#1769ff]/25 dark:border-[#4d91ff]/35 bg-[#eaf2ff]/90 dark:bg-[#1769ff]/20 text-[#1769ff] dark:text-[#8cc0ff] backdrop-blur-md hover:bg-[#dcebff] dark:hover:bg-[#1769ff]/30 active:scale-95 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60"
            >
              <AudioLines className="w-4 h-4" />
              <span className="hidden sm:inline">{t('Voice', 'ভয়েস')}</span>
            </button>

            {isStreaming ? (
              <button
                type="button"
                onClick={handleStopStreaming}
                aria-label="Stop generating"
                className="w-9 h-9 rounded-full bg-gradient-to-br from-[#0b1f3a] via-[#1769ff] to-[#4d91ff] text-white flex items-center justify-center shadow-[0_6px_18px_rgba(23,105,255,0.42)] hover:brightness-110 active:scale-95 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ff9900]/70"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => sendPrompt()}
                disabled={!draft.trim()}
                aria-label={t('Send message', 'মেসেজ পাঠান')}
                title={t('Send message', 'মেসেজ পাঠান')}
                className={`w-9 h-9 rounded-full flex items-center justify-center transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ff9900]/70 ${
                  draft.trim()
                    ? 'bg-gradient-to-br from-[#1769ff] via-[#2b7cff] to-[#ff9900] text-white shadow-[0_6px_20px_rgba(23,105,255,0.42)] hover:brightness-110 active:scale-95'
                    : 'bg-slate-200 dark:bg-slate-700/70 text-slate-400 dark:text-slate-500 cursor-not-allowed'
                }`}
              >
                <ArrowUp className="w-4 h-4 stroke-[2.5]" />
              </button>
            )}
          </div>
        </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="ai-future-shell relative flex flex-1 h-full w-full min-h-0 min-w-0 overflow-hidden text-slate-900 dark:text-slate-100">
      {/* Mobile sidebar backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-20 bg-slate-950/40 backdrop-blur-[2px] sm:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left NexHaat Navy Frosted-Glass Sidebar */}
      {sidebarOpen && (
        <aside
          ref={sidebarRef}
          aria-label="Conversation history"
          className="ai-sidebar-nexhaat ai-sidebar-enter w-[230px] lg:w-[260px] shrink-0 flex flex-col z-30 text-white max-sm:fixed max-sm:inset-y-0 max-sm:left-0 max-sm:shadow-2xl select-none"
        >
          {/* Sidebar top bar: NexHaat AI orb + brand label + collapse toggle */}
          <div className="relative z-10 h-[52px] px-2.5 flex items-center justify-between shrink-0 border-b border-white/[0.08]">
            <button
              type="button"
              onClick={handleNewChat}
              aria-label="NexHaat AI home"
              title="New chat"
              className="flex items-center gap-2.5 px-1.5 py-1 rounded-lg hover:bg-white/[0.08] transition-colors"
            >
              <span className={`ai-orb-future w-7 h-7 shrink-0 ${isStreaming ? 'ai-orb-streaming' : ''}`}>
                <span className="w-full h-full rounded-full bg-[#0b1f3a] flex items-center justify-center text-[#ffb340]">
                  <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                </span>
              </span>
              <span className="text-[14px] font-semibold tracking-tight bg-gradient-to-r from-white via-[#a8ccff] to-[#ffb340] bg-clip-text text-transparent">
                NexHaat AI
              </span>
            </button>

            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close sidebar"
              title="Close sidebar"
              className="w-9 h-9 rounded-lg flex items-center justify-center text-sky-200/80 hover:text-white hover:bg-white/[0.1] transition-colors"
            >
              <PanelLeft className="w-[18px] h-[18px]" />
            </button>
          </div>

          {/* Primary Sidebar Navigation */}
          <nav aria-label="AI navigation" className="relative z-10 px-2.5 pt-3 pb-2 space-y-1 shrink-0">
            <button
              type="button"
              onClick={handleNewChat}
              className="w-full h-9 flex items-center gap-2.5 rounded-xl px-2.5 text-[14px] font-medium text-white bg-gradient-to-r from-[#1769ff]/35 via-[#4d91ff]/20 to-transparent border border-[#4d91ff]/35 hover:from-[#1769ff]/55 hover:to-[#4d91ff]/20 hover:shadow-[0_4px_18px_rgba(23,105,255,0.3)] transition-all"
            >
              <SquarePen className="w-4 h-4 shrink-0 text-[#8cc0ff]" />
              <span className="truncate">{t('New chat', 'নতুন চ্যাট')}</span>
            </button>

            {searchOpen ? (
              <div className="h-9 flex items-center gap-2 rounded-xl px-2.5 bg-white/[0.1] border border-[#4d91ff]/40 backdrop-blur-md">
                <Search className="w-4 h-4 shrink-0 text-[#8cc0ff]" />
                <input
                  ref={searchInputRef}
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape' && !searchQuery) {
                      setSearchOpen(false);
                    }
                  }}
                  placeholder={t('Search chats...', 'চ্যাট খুঁজুন...')}
                  aria-label={t('Search chats', 'চ্যাট খুঁজুন')}
                  className="flex-1 min-w-0 bg-transparent text-[13px] text-white placeholder:text-sky-200/55 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery('');
                    setSearchOpen(false);
                  }}
                  aria-label="Close search"
                  className="p-0.5 rounded text-sky-200/75 hover:text-white"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setToolsMenuOpen(false);
                  setMenuConvId(null);
                  setSearchOpen(true);
                }}
                className="w-full h-9 flex items-center gap-2.5 rounded-xl px-2.5 text-[14px] text-slate-100 hover:bg-white/[0.09] hover:text-white transition-colors"
              >
                <Search className="w-4 h-4 shrink-0 text-[#7db0ff]" />
                <span className="truncate">{t('Search chats', 'চ্যাট খুঁজুন')}</span>
              </button>
            )}

            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setMenuConvId(null);
                  setProfileMenuOpen(false);
                  setToolsMenuOpen((v) => !v);
                }}
                aria-expanded={toolsMenuOpen}
                className={`w-full h-9 flex items-center justify-between rounded-xl px-2.5 text-[14px] text-slate-100 hover:bg-white/[0.09] hover:text-white transition-colors ${
                  toolsMenuOpen ? 'bg-white/[0.1] border border-white/[0.12]' : 'border border-transparent'
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <LayoutGrid className="w-4 h-4 shrink-0 text-[#ff9900]" />
                  <span className="truncate">{t('Studio tools', 'স্টুডিও টুলস')}</span>
                </span>
                <ChevronRight
                  className={`w-3.5 h-3.5 text-sky-200/70 shrink-0 transition-transform ${
                    toolsMenuOpen ? 'rotate-90' : ''
                  }`}
                />
              </button>

              {toolsMenuOpen && (
                <div className="ai-popover-enter mt-1 pl-3 space-y-0.5">
                  {[
                    { id: 'avatar' as const, label: 'AI Avatar', icon: ScanFace, tint: 'text-[#4d91ff]' },
                    { id: 'voice' as const, label: 'Live Voice Chat', icon: AudioLines, tint: 'text-[#6ba6ff]' },
                    { id: 'transcribe' as const, label: 'Transcribe Audio', icon: Mic, tint: 'text-emerald-400' },
                    { id: 'visual' as const, label: 'Visual & Video Studio', icon: Film, tint: 'text-[#ffb340]' },
                    { id: 'music' as const, label: 'Music (Lyria)', icon: Music, tint: 'text-[#ff7847]' },
                    { id: 'science' as const, label: 'Bioscience Lab', icon: FlaskConical, tint: 'text-sky-300' },
                  ].map((tool) => (
                    <button
                      key={tool.id}
                      type="button"
                      onClick={() => {
                        setToolsMenuOpen(false);
                        onOpenStudioMode(tool.id);
                      }}
                      className="w-full h-8 flex items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] text-slate-200 hover:bg-white/[0.1] hover:text-white transition-colors"
                    >
                      <tool.icon className={`w-3.5 h-3.5 shrink-0 ${tool.tint}`} />
                      <span className="truncate">{tool.label}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </nav>

          {/* Scrollable Chat History */}
          <div className="relative z-10 flex-1 overflow-y-auto px-2.5 pt-2 pb-3 space-y-4">
            {showArchived && (
              <div className="flex items-center justify-between px-2.5 py-1 text-xs text-sky-200/80">
                <span>Archived chats</span>
                <button
                  type="button"
                  onClick={() => setShowArchived(false)}
                  className="text-[#ffb340] hover:underline font-medium"
                >
                  Done
                </button>
              </div>
            )}

            {filteredGroups.length === 0 ? (
              <p className="text-[13px] text-sky-200/50 px-2.5 pt-4">
                {showArchived
                  ? 'No archived chats.'
                  : searchQuery.trim()
                    ? 'No matching chats.'
                    : ''}
              </p>
            ) : (
              filteredGroups.map((group) => (
                <div key={group.label} className="space-y-0.5">
                  <p className="px-2.5 pb-1 text-[12px] font-medium text-sky-200/55">
                    {group.label}
                  </p>
                  {group.items.map((conv) => {
                    const isActive = conv.id === activeConversation?.id;
                    const isMenuOpen = menuConvId === conv.id;
                    return (
                      <div
                        key={conv.id}
                        className={`relative group flex items-center h-9 rounded-xl px-2.5 text-[14px] transition-all duration-150 ${
                          isActive || isMenuOpen
                            ? 'bg-gradient-to-r from-[#1769ff]/45 to-[#4d91ff]/18 border border-[#4d91ff]/45 text-white font-medium shadow-[0_4px_16px_rgba(23,105,255,0.25)]'
                            : 'border border-transparent text-slate-200/90 hover:bg-white/[0.08] hover:text-white'
                        }`}
                      >
                        {renamingId === conv.id ? (
                          <form
                            className="flex-1 flex items-center"
                            onSubmit={(e) => {
                              e.preventDefault();
                              handleRenameSubmit(conv.id);
                            }}
                          >
                            <input
                              type="text"
                              value={renameDraft}
                              onChange={(e) => setRenameDraft(e.target.value)}
                              autoFocus
                              onBlur={() => handleRenameSubmit(conv.id)}
                              className="flex-1 min-w-0 px-1.5 py-0.5 text-[13px] rounded border border-[#4d91ff] bg-[#07182b] text-white focus:outline-none"
                            />
                          </form>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setActiveId(conv.id);
                                setMenuConvId(null);
                                if (typeof window !== 'undefined' && window.innerWidth < 768) {
                                  setSidebarOpen(false);
                                }
                              }}
                              className="flex-1 min-w-0 text-left truncate pr-1"
                            >
                              {conv.title}
                            </button>
                            <button
                              type="button"
                              aria-label="Chat options"
                              onClick={(e) => {
                                e.stopPropagation();
                                setToolsMenuOpen(false);
                                setProfileMenuOpen(false);
                                setMenuConvId((cur) => (cur === conv.id ? null : conv.id));
                              }}
                              className={`w-7 h-7 rounded-md flex items-center justify-center shrink-0 text-sky-200/75 hover:text-white transition-opacity ${
                                isMenuOpen ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100'
                              }`}
                            >
                              <MoreHorizontal className="w-4 h-4" />
                            </button>

                            {isMenuOpen && (
                              <div
                                role="menu"
                                className="ai-popover-enter absolute right-1 top-full mt-1 z-40 w-40 rounded-xl border border-[#4d91ff]/30 bg-[#0b1f3a]/95 backdrop-blur-2xl shadow-2xl py-1 text-[13px]"
                              >
                                <button
                                  type="button"
                                  role="menuitem"
                                  onClick={() => {
                                    setMenuConvId(null);
                                    setRenamingId(conv.id);
                                    setRenameDraft(conv.title);
                                  }}
                                  className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-100 hover:bg-white/[0.1]"
                                >
                                  <Pencil className="w-3.5 h-3.5 text-[#7db0ff]" />
                                  <span>Rename</span>
                                </button>
                                <button
                                  type="button"
                                  role="menuitem"
                                  onClick={() => {
                                    setMenuConvId(null);
                                    handleArchiveToggle(conv.id);
                                  }}
                                  className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-100 hover:bg-white/[0.1]"
                                >
                                  {conv.isArchived ? (
                                    <ArchiveRestore className="w-3.5 h-3.5 text-[#ffb340]" />
                                  ) : (
                                    <Archive className="w-3.5 h-3.5 text-[#ffb340]" />
                                  )}
                                  <span>{conv.isArchived ? 'Restore' : 'Archive'}</span>
                                </button>
                                <button
                                  type="button"
                                  role="menuitem"
                                  onClick={() => {
                                    setMenuConvId(null);
                                    handleDeleteConversation(conv.id);
                                  }}
                                  className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-rose-300 hover:bg-rose-500/20"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                  <span>Delete</span>
                                </button>
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              ))
            )}
          </div>

          {/* Bottom ChatGPT-style REAL Account Row + Popover */}
          <div className="relative z-10 p-2.5 border-t border-white/[0.1] shrink-0">
            {profileMenuOpen && (
              <div
                role="menu"
                className="ai-popover-enter absolute bottom-full left-2 right-2 mb-2 rounded-2xl border border-[#4d91ff]/30 bg-[#0b1f3a]/95 backdrop-blur-2xl shadow-2xl p-1.5 space-y-0.5 text-[13px] z-40"
              >
                {realAccount && (
                  <div className="px-3 py-2 border-b border-white/[0.1] mb-0.5">
                    <p className="text-xs font-semibold text-white truncate">
                      {realAccount.name}
                    </p>
                    <p className="text-[11px] text-sky-200/70 truncate">
                      {realAccount.sourceLabel} · {realAccount.role}
                    </p>
                  </div>
                )}

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    setMemoryOpen(true);
                  }}
                  className="w-full flex items-center justify-between rounded-xl px-3 py-2 text-slate-100 hover:bg-white/[0.1] transition-colors"
                >
                  <span className="inline-flex items-center gap-2.5">
                    <Brain className="w-4 h-4 text-[#6ba6ff]" />
                    <span>{t('Memory', 'মেমোরি')}</span>
                  </span>
                  <span className="text-xs text-sky-200/70 tabular-nums">{memoryEntries.length}</span>
                </button>

                {conversations.some((c) => c.isArchived) && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      setShowArchived((v) => !v);
                    }}
                    className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-slate-100 hover:bg-white/[0.1] transition-colors"
                  >
                    <Archive className="w-4 h-4 text-[#ffb340]" />
                    <span>{showArchived ? 'Active chats' : 'Archived chats'}</span>
                  </button>
                )}

                <label className="w-full flex items-center justify-between rounded-xl px-3 py-2 text-slate-100 hover:bg-white/[0.1] transition-colors cursor-pointer">
                  <span>{t('Save chat history', 'চ্যাট সংরক্ষণ')}</span>
                  <input
                    type="checkbox"
                    checked={saveHistoryOptIn}
                    onChange={(e) => setSaveHistoryOptIn(e.target.checked)}
                    className="rounded border-white/30 accent-[#ff9900]"
                  />
                </label>

                <div className="px-3 py-2 border-t border-white/[0.1] mt-0.5 space-y-2">
                  <label className="flex items-center justify-between text-slate-100 cursor-pointer">
                    <span>{t('Auto-read replies', 'স্বয়ংক্রিয়ভাবে পড়ে শোনাও')}</span>
                    <input
                      type="checkbox"
                      checked={autoReadReplies}
                      onChange={(e) => {
                        const checked = e.target.checked;
                        setAutoReadReplies(checked);
                        if (!checked) handleStopSpeaking();
                      }}
                      className="rounded border-white/30 accent-[#ff9900]"
                    />
                  </label>
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] text-sky-200/80">
                      <label htmlFor="ai-voice-speed">{t('Voice speed', 'ভয়েসের গতি')}</label>
                      <span className="tabular-nums">{voiceSpeed.toFixed(2)}x</span>
                    </div>
                    <input
                      id="ai-voice-speed"
                      type="range"
                      min={0.75}
                      max={1.4}
                      step={0.05}
                      value={voiceSpeed}
                      onChange={(e) => setVoiceSpeed(Number(e.target.value))}
                      className="w-full accent-[#ff9900]"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="ai-voice-lang" className="block text-[11px] text-sky-200/80">
                      {t('Voice language (56)', 'ভয়েস ভাষা (৫৬)')}
                    </label>
                    <select
                      id="ai-voice-lang"
                      value={preferredVoiceLang}
                      onChange={(e) => setPreferredVoiceLang(e.target.value)}
                      className="w-full rounded-lg bg-[#0b1f3a] border border-white/20 px-2 py-1 text-[12px] text-white focus:outline-none focus:border-[#4d91ff]"
                    >
                      <option value="auto">{t('Auto-detect', 'স্বয়ংক্রিয়')}</option>
                      {OFFLINE_LANGUAGES.map((entry) => (
                        <option key={entry.code} value={entry.code}>
                          {entry.name} ({entry.nativeName}){entry.rtl ? ' · RTL' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {!realAccount && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      onCloseDrawer();
                      setCurrentView('login');
                    }}
                    className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-[#ffb340] font-medium hover:bg-white/[0.1] transition-colors"
                  >
                    <LogIn className="w-4 h-4" />
                    <span>{t('Sign in to NexHaat', 'নেক্সহাটে সাইন ইন করুন')}</span>
                  </button>
                )}
              </div>
            )}

            {realAccount ? (
              <button
                type="button"
                onClick={() => {
                  setToolsMenuOpen(false);
                  setMenuConvId(null);
                  setProfileMenuOpen((v) => !v);
                }}
                aria-expanded={profileMenuOpen}
                className="w-full flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-left bg-white/[0.06] border border-white/[0.1] hover:bg-white/[0.12] hover:border-[#4d91ff]/40 transition-all"
              >
                <span className="w-8 h-8 rounded-full bg-gradient-to-br from-[#1769ff] via-[#4d91ff] to-[#ff9900] text-white flex items-center justify-center text-xs font-semibold shrink-0 overflow-hidden shadow-[0_2px_12px_rgba(23,105,255,0.45)]">
                  {realAccount.avatar && !avatarFailed ? (
                    <img
                      src={realAccount.avatar}
                      alt=""
                      referrerPolicy="no-referrer"
                      onError={() => setAvatarFailed(true)}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    realAccount.name.trim().charAt(0).toUpperCase()
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] font-medium text-white truncate leading-tight">
                    {realAccount.name}
                  </p>
                  <p className="text-[11px] text-sky-200/70 truncate leading-tight">
                    {realAccount.email || realAccount.sourceLabel}
                  </p>
                </div>
              </button>
            ) : (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    onCloseDrawer();
                    setCurrentView('login');
                  }}
                  className="flex-1 min-w-0 flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-left bg-gradient-to-r from-[#1769ff]/45 to-[#ff9900]/20 border border-[#4d91ff]/45 hover:from-[#1769ff]/65 hover:to-[#ff9900]/30 text-white shadow-[0_4px_16px_rgba(23,105,255,0.28)] transition-all"
                >
                  <span className="w-7 h-7 rounded-full bg-gradient-to-br from-[#1769ff] to-[#ff9900] text-white flex items-center justify-center shrink-0">
                    <LogIn className="w-3.5 h-3.5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[13px] font-semibold truncate leading-tight">
                      {isFlaskAuthLoading ? t('Checking account...', 'অ্যাকাউন্ট দেখা হচ্ছে...') : t('Sign in', 'সাইন ইন করুন')}
                    </p>
                    <p className="text-[11px] text-sky-100/75 truncate leading-tight">
                      {t('NexHaat account', 'নেক্সহাট অ্যাকাউন্ট')}
                    </p>
                  </div>
                </button>
                <button
                  type="button"
                  aria-label="AI preferences"
                  onClick={() => {
                    setToolsMenuOpen(false);
                    setMenuConvId(null);
                    setProfileMenuOpen((v) => !v);
                  }}
                  className="w-9 h-9 rounded-lg flex items-center justify-center text-sky-200/80 hover:text-white hover:bg-white/[0.1] shrink-0"
                >
                  <MoreHorizontal className="w-4 h-4" />
                </button>
              </div>
            )}
          </div>
        </aside>
      )}

      {/* Main Open Canvas */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0 min-h-0 h-full overflow-hidden">
        {/* Minimal 52px Frosted Top Bar */}
        <header className={`ai-brand-rule ${isStreaming ? 'ai-brand-rule-active' : ''} h-[52px] px-3 sm:px-4 flex items-center justify-between shrink-0 bg-white/45 dark:bg-[#07182b]/50 backdrop-blur-xl`}>
          <div className="flex items-center gap-1">
            {!sidebarOpen && (
              <>
                <button
                  type="button"
                  onClick={() => setSidebarOpen(true)}
                  aria-label="Open sidebar"
                  className="w-9 h-9 rounded-lg flex items-center justify-center text-[#0b1f3a] dark:text-sky-200 hover:bg-[#1769ff]/10 dark:hover:bg-white/[0.1] transition-colors"
                >
                  <PanelLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={handleNewChat}
                  aria-label="New chat"
                  className="w-9 h-9 rounded-lg flex items-center justify-center text-[#0b1f3a] dark:text-sky-200 hover:bg-[#1769ff]/10 dark:hover:bg-white/[0.1] transition-colors"
                >
                  <SquarePen className="w-4 h-4" />
                </button>
              </>
            )}
            <span className="ml-1 text-base font-semibold tracking-tight bg-gradient-to-r from-[#0b1f3a] via-[#1769ff] to-[#f85606] dark:from-white dark:via-[#6ba6ff] dark:to-[#ffb340] bg-clip-text text-transparent">
              NexHaat AI
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onOpenStudioMode('avatar')}
              aria-label={t('Run AI Avatar', 'AI Avatar চালু করুন')}
              title={t('Run AI Avatar', 'AI Avatar চালু করুন')}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold text-white bg-gradient-to-r from-[#1769ff] via-[#4d91ff] to-[#ff9900] hover:brightness-110 shadow-[0_4px_16px_rgba(23,105,255,0.35)] transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/70"
            >
              <ScanFace className="w-4 h-4 shrink-0" />
              <span>{t('Avatar', 'Avatar')}</span>
            </button>

            <button
              type="button"
              onClick={onCloseDrawer}
              aria-label="Close AI assistant"
              className="w-9 h-9 rounded-lg flex items-center justify-center text-[#53657c] dark:text-sky-200/80 hover:text-[#0b1f3a] dark:hover:text-white hover:bg-[#1769ff]/10 dark:hover:bg-white/[0.1] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4d91ff]/60"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </header>

        {/* Centered Empty State vs Conversation Stream */}
        {!hasMessages ? (
          <div className="relative flex-1 min-h-0 flex flex-col items-center justify-center px-4 pb-6 sm:pb-8 overflow-y-auto">
            <div className="ai-micro-grid pointer-events-none absolute inset-0" aria-hidden="true" />
            <div className="relative w-full max-w-4xl xl:max-w-5xl space-y-7 text-center ai-msg-enter">
              <div className="space-y-4">
                <div className="ai-orb-float inline-flex">
                  <span className="ai-orb-future w-14 h-14 shadow-[0_14px_40px_rgba(23,105,255,0.34)]">
                    <span className="w-full h-full rounded-full bg-white/95 dark:bg-[#0b1f3a]/95 backdrop-blur-xl flex items-center justify-center text-[#1769ff] dark:text-[#ffb340]">
                      <Sparkles className="w-6 h-6" aria-hidden="true" />
                    </span>
                  </span>
                </div>
                <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight bg-gradient-to-r from-[#0b1f3a] via-[#1769ff] to-[#f85606] dark:from-white dark:via-[#6ba6ff] dark:to-[#ffb340] bg-clip-text text-transparent">
                  {t('What can I help with?', 'আমি কীভাবে সাহায্য করতে পারি?')}
                </h1>
              </div>

              {composerPill}
            </div>
          </div>
        ) : (
          <>
            <div ref={messagesContainerRef} className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 sm:px-6 py-4 space-y-6">
              {activeConversation.messages.map((msg, idx) => {
                const isUser = msg.role === 'user';
                return (
                  <div
                    key={msg.id}
                    className={`ai-msg-enter max-w-4xl xl:max-w-5xl mx-auto w-full flex ${isUser ? 'justify-end' : 'justify-start'}`}
                  >
                    {isUser ? (
                      <div
                        dir={msg.rtl || isRtlLanguage(msg.language) ? 'rtl' : 'ltr'}
                        className="max-w-[82%] rounded-3xl border border-[#1769ff]/20 dark:border-[#4d91ff]/30 bg-[#eaf2ff]/85 dark:bg-[#1769ff]/22 backdrop-blur-xl text-[#0b1f3a] dark:text-[#f3f7ff] px-5 py-3 text-[15px] leading-relaxed shadow-[0_6px_22px_rgba(23,105,255,0.1)]"
                      >
                        <p className="whitespace-pre-wrap break-words">{msg.content}</p>
                        {msg.attachments && msg.attachments.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1.5 text-xs text-[#1769ff] dark:text-[#8cc0ff]">
                            {msg.attachments.map((att, aIdx) => (
                              <span key={aIdx} className="rounded-md bg-white/85 dark:bg-white/10 px-2 py-0.5">
                                {att.name}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="flex items-start gap-3.5 w-full">
                        <span className={`ai-orb-future w-7 h-7 shrink-0 mt-0.5 ${msg.streaming ? 'ai-orb-streaming' : ''}`}>
                          <span className="w-full h-full rounded-full bg-white dark:bg-[#0b1f3a] flex items-center justify-center text-[#1769ff] dark:text-[#ffb340]">
                            <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                          </span>
                        </span>

                        <div className="flex-1 min-w-0 space-y-3">
                          {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                            <div className="text-xs text-neutral-500 dark:text-neutral-400">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedToolsMsgId((cur) => (cur === msg.id ? null : msg.id))
                                }
                                className="inline-flex items-center gap-1 hover:text-neutral-800 dark:hover:text-neutral-200"
                              >
                                {expandedToolsMsgId === msg.id ? (
                                  <ChevronDown className="w-3 h-3" />
                                ) : (
                                  <ChevronRight className="w-3 h-3" />
                                )}
                                <span>
                                  {msg.toolsUsed.length === 1
                                    ? msg.toolsUsed[0].replace(/_/g, ' ')
                                    : `Used ${msg.toolsUsed.length} tools`}
                                </span>
                              </button>
                              {expandedToolsMsgId === msg.id && (
                                <div className="mt-1 pl-4 flex flex-wrap gap-1.5 font-mono text-[11px]">
                                  {msg.toolsUsed.map((tool) => (
                                    <span
                                      key={tool}
                                      className="rounded bg-neutral-100 dark:bg-neutral-800 px-1.5 py-0.5"
                                    >
                                      {tool}
                                    </span>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}

                          {/* Open editorial prose — continuous phase animations while thinking, searching, finding & responding */}
                          <div
                            dir={msg.rtl || isRtlLanguage(msg.language) ? 'rtl' : 'ltr'}
                            className="text-[15px] leading-7 text-neutral-900 dark:text-neutral-100"
                          >
                            {msg.content ? (
                              <>
                                <SafeMarkdown content={msg.content} className="text-[15px] leading-7" />
                                {msg.streaming && (() => {
                                  const activePhase: StreamPhase =
                                    streamPhase === 'idle' ? 'responding' : streamPhase;
                                  const fallbackLabel =
                                    activePhase === 'searching'
                                      ? t('Searching...', 'খুঁজছি...')
                                      : activePhase === 'finding'
                                        ? t('Finding matches...', 'সেরা ফলাফল বের করছি...')
                                        : activePhase === 'thinking'
                                          ? t('Thinking...', 'চিন্তা করছি...')
                                          : t('Responding...', 'উত্তর লিখছি...');
                                  return (
                                    <div className="mt-2.5 max-w-md space-y-1.5" role="status" aria-live="polite">
                                      <div className="inline-flex items-center gap-2.5">
                                        {activePhase === 'searching' || activePhase === 'finding' ? (
                                          <span className="ai-radar-wrap" aria-hidden="true">
                                            <span className="ai-radar-ring" />
                                            <span className="ai-radar-ring ai-radar-ring-amber" />
                                            {activePhase === 'searching' ? (
                                              <Search className="w-3.5 h-3.5 text-[#1769ff] dark:text-[#6ba6ff]" />
                                            ) : (
                                              <Compass className="w-3.5 h-3.5 text-[#f85606] dark:text-[#ffb340]" />
                                            )}
                                          </span>
                                        ) : (
                                          <span className="inline-flex items-end gap-[2.5px] h-3.5" aria-hidden="true">
                                            <span className="ai-wave-bar ai-wave-bar-1" />
                                            <span className="ai-wave-bar ai-wave-bar-2" />
                                            <span className="ai-wave-bar ai-wave-bar-3" />
                                            <span className="ai-wave-bar ai-wave-bar-4" />
                                          </span>
                                        )}
                                        <span className="text-xs font-semibold bg-gradient-to-r from-[#1769ff] via-[#4d91ff] to-[#ff9900] dark:from-[#6ba6ff] dark:via-[#a8ccff] dark:to-[#ffb340] bg-clip-text text-transparent">
                                          {streamStatus || fallbackLabel}
                                        </span>
                                        <span className="ai-stream-cursor" aria-hidden="true" />
                                      </div>
                                      <div className="ai-progress-track h-[2px] w-full max-w-[220px]" aria-hidden="true" />
                                    </div>
                                  );
                                })()}
                              </>
                            ) : (
                              (() => {
                                const activePhase: StreamPhase =
                                  streamPhase === 'idle' ? 'thinking' : streamPhase;
                                const fallbackLabel =
                                  activePhase === 'searching'
                                    ? t('Searching...', 'খুঁজছি...')
                                    : activePhase === 'finding'
                                      ? t('Finding the best matches...', 'সেরা ফলাফল বের করছি...')
                                      : activePhase === 'responding'
                                        ? t('Preparing response...', 'উত্তর তৈরি করছি...')
                                        : t('Thinking...', 'চিন্তা করছি...');
                                return (
                                  <div
                                    className="inline-flex items-center gap-2.5 py-1.5 text-xs font-medium text-slate-600 dark:text-sky-200/80"
                                    role="status"
                                    aria-live="polite"
                                  >
                                    {activePhase === 'searching' ? (
                                      <Search className="w-3.5 h-3.5 text-[#1769ff] dark:text-[#6ba6ff]" aria-hidden="true" />
                                    ) : activePhase === 'finding' ? (
                                      <Compass className="w-3.5 h-3.5 text-[#f85606] dark:text-[#ffb340]" aria-hidden="true" />
                                    ) : (
                                      <span className="inline-flex items-center gap-1" aria-hidden="true">
                                        <span className="ai-dot ai-dot-1" />
                                        <span className="ai-dot ai-dot-2" />
                                        <span className="ai-dot ai-dot-3" />
                                      </span>
                                    )}
                                    <span>{streamStatus || fallbackLabel}</span>
                                  </div>
                                );
                              })()
                            )}
                          </div>

                          {/* Human confirmation action card */}
                          {msg.pendingAction && (
                            <div className="rounded-2xl border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-800/60 p-3.5 space-y-2 text-sm max-w-md">
                              <p className="font-semibold">Confirmation required</p>
                              <p className="text-neutral-600 dark:text-neutral-300 text-xs">
                                {msg.pendingAction.summary}
                              </p>
                              {msg.pendingAction.status === 'pending' ? (
                                <div className="flex gap-2 pt-1">
                                  <button
                                    type="button"
                                    onClick={() => handleConfirmAction(msg.id, msg.pendingAction!)}
                                    className="rounded-full bg-neutral-900 dark:bg-white text-white dark:text-neutral-900 px-4 py-1.5 text-xs font-semibold hover:opacity-90"
                                  >
                                    Confirm
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleCancelAction(msg.id, msg.pendingAction!)}
                                    className="rounded-full border border-neutral-300 dark:border-neutral-600 px-4 py-1.5 text-xs font-medium"
                                  >
                                    Cancel
                                  </button>
                                </div>
                              ) : (
                                <p className="text-xs font-medium capitalize text-neutral-500">
                                  Status: {msg.pendingAction.status}
                                </p>
                              )}
                            </div>
                          )}

                          {/* Product cards */}
                          {msg.products && msg.products.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                              {msg.products.map((prod, pIdx) => {
                                const catalogMatch = products.find(
                                  (p) => p.slug === prod.slug || p.id === prod.id,
                                );
                                const imageSrc = prod.image || catalogMatch?.image;
                                const stockLabel =
                                  prod.stock_state === 'out_of_stock'
                                    ? 'Out of stock'
                                    : prod.stock_state === 'low_stock'
                                      ? `Low stock (${prod.stock ?? 0})`
                                      : prod.stock_state === 'in_stock'
                                        ? 'In stock'
                                        : null;
                                return (
                                  <div
                                    key={`${prod.slug}-${pIdx}`}
                                    className="flex items-center gap-3 rounded-2xl border border-[#1769ff]/15 dark:border-[#4d91ff]/20 bg-white/75 dark:bg-[#0b1f3a]/60 backdrop-blur-xl p-2.5 transition-all duration-200 hover:-translate-y-0.5 hover:border-[#1769ff]/45 dark:hover:border-[#ff9900]/45 hover:shadow-[0_10px_28px_rgba(23,105,255,0.16)]"
                                  >
                                    {imageSrc && (
                                      <img
                                        src={imageSrc}
                                        alt={prod.name}
                                        className="w-12 h-12 rounded-xl object-cover bg-slate-100 dark:bg-slate-800 shrink-0"
                                      />
                                    )}
                                    <div className="flex-1 min-w-0">
                                      <button
                                        type="button"
                                        onClick={() => {
                                          navigateToProduct(prod.slug);
                                          onCloseDrawer();
                                        }}
                                        className="block w-full text-left font-medium text-xs text-[#0b1f3a] dark:text-white truncate hover:text-[#1769ff] dark:hover:text-[#ffb340]"
                                      >
                                        {prod.name}
                                      </button>
                                      <div className="flex items-center gap-1.5 mt-0.5">
                                        <p className="text-xs font-semibold text-[#1769ff] dark:text-[#ffb340] tabular-nums">
                                          {formatPrice(Number(prod.price) || 0)}
                                        </p>
                                        {prod.previous_price && Number(prod.previous_price) > Number(prod.price) && (
                                          <span className="text-[11px] text-slate-400 line-through tabular-nums">
                                            {formatPrice(Number(prod.previous_price))}
                                          </span>
                                        )}
                                      </div>
                                      {(prod.shop_name || stockLabel) && (
                                        <p className="text-[10px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
                                          {[prod.shop_name, stockLabel].filter(Boolean).join(' · ')}
                                        </p>
                                      )}
                                    </div>
                                    {catalogMatch && (
                                      <button
                                        type="button"
                                        aria-label={`Add ${prod.name} to cart`}
                                        onClick={() => addToCart(catalogMatch)}
                                        className="w-8 h-8 rounded-full bg-gradient-to-br from-[#1769ff] to-[#f85606] text-white flex items-center justify-center hover:brightness-110 active:scale-95 transition-all shrink-0 shadow-[0_3px_12px_rgba(23,105,255,0.35)]"
                                      >
                                        <ShoppingBag className="w-3.5 h-3.5" />
                                      </button>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          )}

                          {/* Approved Shop Cards */}
                          {msg.shops && msg.shops.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                              {msg.shops.map((shop) => (
                                <div
                                  key={shop.slug}
                                  className="flex items-start gap-2.5 rounded-2xl border border-[#1769ff]/15 dark:border-[#4d91ff]/20 bg-white/75 dark:bg-[#0b1f3a]/60 backdrop-blur-xl p-3"
                                >
                                  <span className="w-8 h-8 rounded-xl bg-[#eaf2ff] dark:bg-[#1769ff]/20 text-[#1769ff] dark:text-[#8cc0ff] flex items-center justify-center shrink-0">
                                    <Store className="w-4 h-4" />
                                  </span>
                                  <div className="min-w-0 flex-1">
                                    <p className="text-xs font-semibold text-[#0b1f3a] dark:text-white truncate">
                                      {shop.store_name}
                                    </p>
                                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                                      {shop.product_count} products
                                      {shop.rating ? ` · ${shop.rating}★` : ''}
                                    </p>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}

                          {/* Live Stock Summary Card (Seller / Admin only) */}
                          {msg.stockSummary && (
                            <div className="rounded-2xl border border-[#1769ff]/15 dark:border-[#4d91ff]/25 bg-white/75 dark:bg-[#0b1f3a]/60 backdrop-blur-xl p-3.5 space-y-2.5 max-w-lg">
                              <div className="flex items-center gap-2 text-xs font-semibold text-[#0b1f3a] dark:text-white">
                                <Boxes className="w-4 h-4 text-[#1769ff] dark:text-[#ffb340]" />
                                <span>Live inventory summary</span>
                              </div>
                              <div className="grid grid-cols-3 gap-2 text-center">
                                <div className="rounded-xl bg-emerald-50/80 dark:bg-emerald-950/40 p-2">
                                  <p className="text-sm font-semibold text-emerald-700 dark:text-emerald-300 tabular-nums">
                                    {msg.stockSummary.in_stock_count}
                                  </p>
                                  <p className="text-[10px] text-slate-600 dark:text-slate-300">In stock</p>
                                </div>
                                <div className="rounded-xl bg-amber-50/80 dark:bg-amber-950/40 p-2">
                                  <p className="text-sm font-semibold text-amber-700 dark:text-amber-300 tabular-nums">
                                    {msg.stockSummary.low_stock_count}
                                  </p>
                                  <p className="text-[10px] text-slate-600 dark:text-slate-300">Low stock</p>
                                </div>
                                <div className="rounded-xl bg-rose-50/80 dark:bg-rose-950/40 p-2">
                                  <p className="text-sm font-semibold text-rose-700 dark:text-rose-300 tabular-nums">
                                    {msg.stockSummary.out_of_stock_count}
                                  </p>
                                  <p className="text-[10px] text-slate-600 dark:text-slate-300">Out of stock</p>
                                </div>
                              </div>
                              {msg.stockSummary.low_stock_items.length > 0 && (
                                <ul className="space-y-1 text-[11px] text-slate-600 dark:text-slate-300 pt-1 border-t border-slate-200/70 dark:border-white/10">
                                  {msg.stockSummary.low_stock_items.slice(0, 5).map((item) => (
                                    <li key={item.id} className="flex items-center justify-between gap-2">
                                      <span className="truncate">{item.name}</span>
                                      <span className="tabular-nums font-medium text-amber-600 dark:text-amber-300 shrink-0">
                                        {item.stock} left
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          )}

                          {/* Live Order Status Cards (Ownership-scoped) */}
                          {msg.orders && msg.orders.length > 0 && (
                            <div className="space-y-2 max-w-lg pt-1">
                              {msg.orders.map((order) => (
                                <div
                                  key={order.order_number}
                                  className="rounded-2xl border border-[#1769ff]/15 dark:border-[#4d91ff]/20 bg-white/75 dark:bg-[#0b1f3a]/60 backdrop-blur-xl p-3 flex items-start gap-2.5"
                                >
                                  <span className="w-8 h-8 rounded-xl bg-[#eaf2ff] dark:bg-[#1769ff]/20 text-[#1769ff] dark:text-[#8cc0ff] flex items-center justify-center shrink-0">
                                    <Package className="w-4 h-4" />
                                  </span>
                                  <div className="min-w-0 flex-1 text-xs">
                                    <div className="flex items-center justify-between gap-2">
                                      <p className="font-semibold text-[#0b1f3a] dark:text-white">{order.order_number}</p>
                                      <p className="font-semibold text-[#1769ff] dark:text-[#ffb340] tabular-nums">
                                        {formatPrice(Number(order.total) || 0)}
                                      </p>
                                    </div>
                                    <p className="text-[11px] text-slate-600 dark:text-slate-300 capitalize mt-0.5">
                                      Status: {order.status} · Delivery: {order.delivery_status}
                                    </p>
                                    {order.latest_event && (
                                      <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 truncate">
                                        {order.latest_event.description}
                                      </p>
                                    )}
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}

                          {/* Active Promotion Cards */}
                          {msg.promotions && msg.promotions.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1 max-w-lg">
                              {msg.promotions.map((promo) => (
                                <div
                                  key={promo.code}
                                  className="rounded-xl border border-[#ff9900]/25 bg-amber-50/70 dark:bg-[#ff9900]/10 p-2.5 flex items-start gap-2"
                                >
                                  <Tag className="w-3.5 h-3.5 text-[#f85606] dark:text-[#ffb340] mt-0.5 shrink-0" />
                                  <div className="min-w-0 text-xs">
                                    <p className="font-mono font-semibold text-[#0b1f3a] dark:text-white">{promo.code}</p>
                                    <p className="text-[11px] text-slate-600 dark:text-slate-300 truncate">{promo.name}</p>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}

                          {/* Grounded web sources */}
                          {msg.groundingSources && msg.groundingSources.length > 0 && (
                            <div className="flex flex-wrap gap-1.5 text-xs">
                              {msg.groundingSources
                                .filter((s) => isSafeExternalUrl(s.uri))
                                .map((s, sIdx) => (
                                  <a
                                    key={sIdx}
                                    href={s.uri}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 rounded-full border border-neutral-200 dark:border-neutral-700 px-2.5 py-1 text-neutral-700 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                                  >
                                    <span className="truncate max-w-[180px]">{s.title}</span>
                                    <ExternalLink className="w-3 h-3 shrink-0" />
                                  </a>
                                ))}
                            </div>
                          )}

                          {/* Grounded Maps places */}
                          {msg.groundingPlaces && msg.groundingPlaces.length > 0 && (
                            <div className="flex flex-wrap gap-1.5 text-xs">
                              {msg.groundingPlaces
                                .filter((p) => isSafeExternalUrl(p.uri))
                                .map((place, pIdx) => (
                                  <a
                                    key={pIdx}
                                    href={place.uri}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 rounded-full border border-neutral-200 dark:border-neutral-700 px-2.5 py-1 text-neutral-700 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                                  >
                                    <span>{place.title}</span>
                                    <ExternalLink className="w-3 h-3 shrink-0" />
                                  </a>
                                ))}
                            </div>
                          )}

                          {/* Quiet action bar */}
                          {!msg.streaming && (
                            <div className="flex items-center gap-0.5 text-neutral-500 dark:text-neutral-400">
                              <button
                                type="button"
                                onClick={() => handleCopy(msg)}
                                aria-label="Copy response"
                                title="Copy"
                                className="p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-neutral-800 dark:hover:text-neutral-200"
                              >
                                {copiedMsgId === msg.id ? (
                                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                                ) : (
                                  <Copy className="w-3.5 h-3.5" />
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleFeedback(msg.id, 'up')}
                                aria-label="Good response"
                                title="Good response"
                                className={`p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 ${
                                  msg.feedback === 'up' ? 'text-emerald-600 dark:text-emerald-400' : ''
                                }`}
                              >
                                <ThumbsUp className="w-3.5 h-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleFeedback(msg.id, 'down')}
                                aria-label="Bad response"
                                title="Bad response"
                                className={`p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 ${
                                  msg.feedback === 'down' ? 'text-rose-600 dark:text-rose-400' : ''
                                }`}
                              >
                                <ThumbsDown className="w-3.5 h-3.5" />
                              </button>
                              {msg.content.trim() && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => handleSpeakMessage(msg)}
                                    aria-label={speakingMsgId === msg.id ? 'Stop reading aloud' : 'Read aloud'}
                                    title={speakingMsgId === msg.id ? 'Stop speaking' : 'Listen offline'}
                                    className={`inline-flex items-center gap-1 p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 ${
                                      speakingMsgId === msg.id ? 'text-[#1769ff] dark:text-[#ffb340]' : ''
                                    }`}
                                  >
                                    {speakingMsgId === msg.id ? (
                                      <>
                                        <VolumeX className="w-3.5 h-3.5" />
                                        <span className="inline-flex items-end gap-[2px] h-3" aria-hidden="true">
                                          <span className="ai-wave-bar ai-wave-bar-1" />
                                          <span className="ai-wave-bar ai-wave-bar-2" />
                                          <span className="ai-wave-bar ai-wave-bar-3" />
                                        </span>
                                      </>
                                    ) : (
                                      <Volume2 className="w-3.5 h-3.5" />
                                    )}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleSpeakMessage(msg, true)}
                                    aria-label="Repeat spoken reply"
                                    title="Repeat"
                                    className="p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-neutral-800 dark:hover:text-neutral-200"
                                  >
                                    <Repeat className="w-3.5 h-3.5" />
                                  </button>
                                </>
                              )}
                              {idx > 0 && activeConversation.messages[idx - 1]?.role === 'user' && (
                                <button
                                  type="button"
                                  onClick={() => sendPrompt(activeConversation.messages[idx - 1].content)}
                                  aria-label="Regenerate response"
                                  title="Try again"
                                  className="p-1.5 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-neutral-800 dark:hover:text-neutral-200"
                                >
                                  <RotateCcw className="w-3.5 h-3.5" />
                                </button>
                              )}
                              {(msg.answerSource || msg.dataFreshness) && (
                                <span className="ml-2 inline-flex items-center gap-1 text-[11px] text-slate-400 dark:text-slate-500">
                                  <Database className="w-3 h-3 shrink-0" aria-hidden="true" />
                                  <span>
                                    {msg.answerSource === 'online_ai'
                                      ? 'Online AI'
                                      : msg.answerSource === 'local_deterministic'
                                        ? 'Offline calculation'
                                        : msg.answerSource === 'local_translation'
                                          ? 'Offline translation'
                                          : msg.answerSource === 'local_preview'
                                            ? 'Local catalog preview'
                                            : msg.answerSource === 'local_faq'
                                              ? 'Verified FAQ'
                                              : msg.answerSource === 'local_policy'
                                                ? 'Store policy'
                                                : msg.cacheHit
                                                  ? 'Database (cached)'
                                                  : 'Live database'}
                                  </span>
                                </span>
                              )}
                            </div>
                          )}

                          {/* Follow-up suggestions */}
                          {!msg.streaming &&
                            msg.followUps &&
                            msg.followUps.length > 0 &&
                            idx === activeConversation.messages.length - 1 && (
                              <div className="flex flex-wrap gap-1.5 pt-1">
                                {msg.followUps.slice(0, 3).map((prompt) => (
                                  <button
                                    key={prompt}
                                    type="button"
                                    onClick={() => sendPrompt(prompt)}
                                    className="rounded-full border border-neutral-200 dark:border-neutral-700 px-3 py-1 text-xs text-neutral-600 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors"
                                  >
                                    {prompt}
                                  </button>
                                ))}
                              </div>
                            )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>

            {/* Bottom docked floating composer */}
            <div className="px-3 sm:px-4 pb-2.5 pt-1.5 shrink-0">
              {composerPill}
            </div>
          </>
        )}
      </div>

      {/* Opt-in Memory Manager Modal */}
      {memoryOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Saved AI memory"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-md p-4"
        >
          <div className="ai-popover-enter w-full max-w-md rounded-2xl border border-[#1769ff]/20 dark:border-[#4d91ff]/25 bg-white/90 dark:bg-[#0b1f3a]/90 backdrop-blur-2xl shadow-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Brain className="w-4 h-4 text-[#1769ff] dark:text-[#4d91ff]" />
                <h3 className="text-sm font-semibold">Saved memory</h3>
              </div>
              <button
                type="button"
                onClick={() => setMemoryOpen(false)}
                aria-label="Close memory manager"
                className="p-1 rounded-lg hover:bg-neutral-100 dark:hover:bg-neutral-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <label className="flex items-center justify-between text-xs text-neutral-600 dark:text-neutral-300">
              <span>Use saved preferences in replies</span>
              <input
                type="checkbox"
                checked={useMemoryOptIn}
                onChange={(e) => setUseMemoryOptIn(e.target.checked)}
                className="rounded border-neutral-300 accent-neutral-900 dark:accent-white"
              />
            </label>

            <form onSubmit={handleSaveMemory} className="space-y-2">
              <input
                type="text"
                value={memKey}
                onChange={(e) => setMemKey(e.target.value)}
                placeholder="Label (e.g. Preferred language)"
                className="w-full rounded-xl border border-neutral-200 dark:border-neutral-600 bg-neutral-50 dark:bg-neutral-800 px-3 py-2 text-xs focus:outline-none focus:ring-1 focus:ring-neutral-400"
              />
              <input
                type="text"
                value={memValue}
                onChange={(e) => setMemValue(e.target.value)}
                placeholder="Preference (e.g. Prefer Bangla replies)"
                className="w-full rounded-xl border border-neutral-200 dark:border-neutral-600 bg-neutral-50 dark:bg-neutral-800 px-3 py-2 text-xs focus:outline-none focus:ring-1 focus:ring-neutral-400"
              />
              {memError && <p className="text-xs text-rose-600 dark:text-rose-400">{memError}</p>}
              <div className="flex items-center justify-between">
                <button
                  type="submit"
                  className="rounded-full bg-neutral-900 dark:bg-white text-white dark:text-neutral-900 px-4 py-1.5 text-xs font-semibold"
                >
                  Save
                </button>
                {memoryEntries.length > 0 && (
                  <button
                    type="button"
                    onClick={handleClearAllMemory}
                    className="text-xs text-rose-600 dark:text-rose-400 hover:underline"
                  >
                    Clear all
                  </button>
                )}
              </div>
            </form>

            <div className="max-h-48 overflow-y-auto divide-y divide-neutral-200 dark:divide-neutral-700">
              {memoryEntries.length === 0 ? (
                <p className="text-xs text-neutral-500 py-4 text-center">
                  No saved preferences yet. Passwords and payment details are blocked.
                </p>
              ) : (
                memoryEntries.map((entry) => (
                  <div key={entry.id} className="py-2.5 flex items-start justify-between gap-2 text-xs">
                    <div>
                      <p className="font-semibold">{entry.key}</p>
                      <p className="text-neutral-600 dark:text-neutral-300">{entry.value}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDeleteMemoryEntry(entry)}
                      aria-label={`Delete ${entry.key}`}
                      className="p-1 text-neutral-400 hover:text-rose-500"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
