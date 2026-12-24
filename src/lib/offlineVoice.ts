/**
 * Browser-native offline voice controller (SpeechSynthesis TTS + capability
 * reporting for Web Speech STT). Zero paid API calls, zero audio uploads.
 *
 * Honest capability boundary: true full-duplex neural voice is NOT supported
 * without dedicated local/server neural models; barge-in stop IS supported so
 * starting dictation or clicking Stop immediately halts spoken output.
 */

import { getLanguageEntry } from './offlineLanguageRegistry';

export interface VoiceCapabilityReport {
  sttSupported: boolean;
  ttsSupported: boolean;
  trueFullDuplex: false;
  bargeInStopSupported: true;
  offlineServerModelsInstalled: false;
  mode: 'browser_native' | 'text_only';
  note: string;
}

export interface SpeakOptions {
  language?: string;
  rate?: number;
  pitch?: number;
  voiceURI?: string;
  onStart?: () => void;
  onEnd?: () => void;
  onError?: (reason: string) => void;
}

export function getVoiceCapabilityReport(): VoiceCapabilityReport {
  if (typeof window === 'undefined') {
    return {
      sttSupported: false,
      ttsSupported: false,
      trueFullDuplex: false,
      bargeInStopSupported: true,
      offlineServerModelsInstalled: false,
      mode: 'text_only',
      note: 'Browser voice APIs are unavailable during server rendering.',
    };
  }
  const win = window as unknown as {
    SpeechRecognition?: unknown;
    webkitSpeechRecognition?: unknown;
    speechSynthesis?: SpeechSynthesis;
  };
  const sttSupported = Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
  const ttsSupported = typeof win.speechSynthesis !== 'undefined';
  return {
    sttSupported,
    ttsSupported,
    trueFullDuplex: false,
    bargeInStopSupported: true,
    offlineServerModelsInstalled: false,
    mode: sttSupported || ttsSupported ? 'browser_native' : 'text_only',
    note: sttSupported || ttsSupported
      ? 'Uses browser-native speech recognition and synthesis with barge-in stop. True full-duplex neural voice requires optional local models.'
      : 'This browser does not expose Web Speech APIs. Text chat remains fully available.',
  };
}

export function listAvailableVoices(): SpeechSynthesisVoice[] {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return [];
  try {
    return window.speechSynthesis.getVoices();
  } catch {
    return [];
  }
}

export function pickBestVoiceForLanguage(
  languageCode?: string | null,
  preferredVoiceURI?: string,
): SpeechSynthesisVoice | null {
  const voices = listAvailableVoices();
  if (voices.length === 0) return null;

  if (preferredVoiceURI) {
    const exactUri = voices.find((v) => v.voiceURI === preferredVoiceURI);
    if (exactUri) return exactUri;
  }

  const entry = getLanguageEntry(languageCode);
  const targetBcp = (entry?.bcp47 || languageCode || 'en-US').toLowerCase();
  const baseLang = targetBcp.split('-')[0];

  return (
    voices.find((v) => v.lang.toLowerCase() === targetBcp) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(`${baseLang}-`)) ??
    voices.find((v) => v.lang.toLowerCase() === baseLang) ??
    voices.find((v) => v.default) ??
    voices[0] ??
    null
  );
}

/** Strip markdown formatting so read-aloud sounds natural and clean. */
export function cleanTextForSpeech(text: string): string {
  return String(text || '')
    .replace(/```[\s\S]*?```/g, ' code block omitted. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*•]\s+/gm, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function splitIntoSpeechChunks(text: string, maxLen = 220): string[] {
  const cleaned = cleanTextForSpeech(text);
  if (!cleaned) return [];
  const sentences = cleaned.split(/(?<=[.?!।])\s+/);
  const chunks: string[] = [];
  let current = '';
  for (const sentence of sentences) {
    if (!sentence) continue;
    if ((current + ' ' + sentence).trim().length <= maxLen) {
      current = (current + ' ' + sentence).trim();
    } else {
      if (current) chunks.push(current);
      if (sentence.length <= maxLen) {
        current = sentence;
      } else {
        for (let i = 0; i < sentence.length; i += maxLen) {
          chunks.push(sentence.slice(i, i + maxLen));
        }
        current = '';
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

let activeRunId = 0;

export function stopSpeech(): void {
  activeRunId += 1;
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // Ignore browser quirks when canceling idle synthesis.
    }
  }
}

export function pauseSpeech(): void {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.pause();
    } catch {
      // No-op if unsupported.
    }
  }
}

export function resumeSpeech(): void {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.resume();
    } catch {
      // No-op if unsupported.
    }
  }
}

export function speakText(text: string, options: SpeakOptions = {}): boolean {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    options.onError?.('Read-aloud is not supported in this browser.');
    return false;
  }
  const chunks = splitIntoSpeechChunks(text);
  if (chunks.length === 0) return false;

  stopSpeech();
  const myRunId = activeRunId;
  const synth = window.speechSynthesis;
  const entry = getLanguageEntry(options.language);
  const voice = pickBestVoiceForLanguage(options.language, options.voiceURI);
  const rate = Math.min(1.6, Math.max(0.65, Number(options.rate ?? 1)));
  const pitch = Math.min(1.3, Math.max(0.8, Number(options.pitch ?? 1)));

  let index = 0;
  let started = false;

  const speakNext = () => {
    if (myRunId !== activeRunId) return;
    if (index >= chunks.length) {
      options.onEnd?.();
      return;
    }
    const utterance = new SpeechSynthesisUtterance(chunks[index++]);
    utterance.rate = rate;
    utterance.pitch = pitch;
    utterance.lang = voice?.lang || entry?.bcp47 || 'en-US';
    if (voice) utterance.voice = voice;

    utterance.onstart = () => {
      if (myRunId !== activeRunId) return;
      if (!started) {
        started = true;
        options.onStart?.();
      }
    };
    utterance.onend = () => {
      if (myRunId !== activeRunId) return;
      speakNext();
    };
    utterance.onerror = (evt) => {
      if (myRunId !== activeRunId) return;
      if (evt.error === 'canceled' || evt.error === 'interrupted') {
        options.onEnd?.();
        return;
      }
      options.onError?.(`Speech error: ${evt.error || 'unavailable'}`);
    };

    try {
      synth.speak(utterance);
    } catch {
      options.onError?.('Unable to start speech synthesis.');
    }
  };

  speakNext();
  return true;
}
