import { AppLanguage } from '../types';

export interface SpeechAlternative {
  transcript: string;
  confidence?: number;
}

export interface SpeechResult {
  isFinal?: boolean;
  length: number;
  [index: number]: SpeechAlternative;
}

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechResult;
  };
}

export interface SpeechRecognitionErrorLike {
  error: string;
  message?: string;
}

export interface BrowserSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

export type SpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

/**
 * Detects whether the browser supports the W3C Web Speech API SpeechRecognition
 * (either standard SpeechRecognition or webkitSpeechRecognition).
 */
export function isWebSpeechSupported(): boolean {
  if (typeof window === 'undefined') return false;
  const win = window as Window & {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
}

/**
 * Returns the SpeechRecognition constructor if available in the browser.
 */
export function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  if (typeof window === 'undefined') return null;
  const win = window as Window & {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

/**
 * Maps an application language or speech language code to a valid BCP 47 speech recognition locale.
 */
export function getSpeechLocale(lang: AppLanguage | string): string {
  switch (lang) {
    case 'bn':
    case 'bn-BD':
      return 'bn-BD';
    case 'en':
    case 'en-US':
    default:
      return 'en-US';
  }
}

/**
 * Cleans a spoken transcript into a crisp marketplace search query.
 * Strips out conversational lead-in phrases (e.g. "search for", "find me", "খুঁজুন", etc.)
 * and removes trailing punctuation.
 */
export function cleanVoiceQuery(rawTranscript: string): string {
  if (!rawTranscript) return '';
  let cleaned = rawTranscript.trim();

  // Strip trailing punctuation like . , ! ?
  cleaned = cleaned.replace(/[.,!?।]+$/g, '').trim();

  // English voice search prefixes
  const englishPrefixes = [
    /^search\s+(for\s+)?/i,
    /^find\s+(me\s+)?/i,
    /^look\s+for\s+/i,
    /^show\s+me\s+/i,
    /^i\s+want\s+(to\s+buy\s+)?/i,
    /^buy\s+/i,
    /^please\s+search\s+(for\s+)?/i,
    /^please\s+find\s+/i,
  ];

  for (const prefix of englishPrefixes) {
    if (prefix.test(cleaned)) {
      cleaned = cleaned.replace(prefix, '').trim();
      break;
    }
  }

  // Bengali voice search prefixes & suffixes
  const bengaliPrefixes = [
    /^(দয়া\s*করে\s*)?খুঁজুন\s+/i,
    /^(দয়া\s*করে\s*)?খুঁজে\s*দিন\s+/i,
    /^আমাকে\s+/i,
    /^দেখাও\s+/i,
    /^কিনতে\s*চাই\s+/i,
  ];

  for (const prefix of bengaliPrefixes) {
    if (prefix.test(cleaned)) {
      cleaned = cleaned.replace(prefix, '').trim();
      break;
    }
  }

  const bengaliSuffixes = [
    /\s+খুঁজুন$/i,
    /\s+খুঁজে\s*দিন$/i,
    /\s+দেখাও$/i,
    /\s+কিনতে\s*চাই$/i,
    /\s+চাই$/i,
  ];

  for (const suffix of bengaliSuffixes) {
    if (suffix.test(cleaned)) {
      cleaned = cleaned.replace(suffix, '').trim();
      break;
    }
  }

  return cleaned.trim();
}

/**
 * Extracts accumulated final and interim transcript segments from a SpeechRecognitionEvent.
 */
export function extractSpeechTranscripts(
  event: SpeechRecognitionEventLike,
): { interim: string; final: string; combined: string } {
  let interim = '';
  let final = '';

  for (let i = 0; i < event.results.length; ++i) {
    const result = event.results[i];
    const transcriptText = result[0]?.transcript || '';
    if (result.isFinal) {
      final += (final ? ' ' : '') + transcriptText;
    } else {
      interim += (interim ? ' ' : '') + transcriptText;
    }
  }

  const combined = (final + (interim ? ' ' + interim : '')).trim();
  return { interim: interim.trim(), final: final.trim(), combined };
}

/**
 * Translates Web Speech API error codes into friendly user messages.
 */
export function getSpeechErrorMessage(error: string, language: AppLanguage | string): string {
  const isBn = language === 'bn' || language === 'bn-BD';

  switch (error) {
    case 'not-allowed':
    case 'service-not-allowed':
      return isBn
        ? 'মাইক্রোফোন ব্যবহারের অনুমতি বন্ধ আছে। ব্রাউজার সেটিংসে গিয়ে অনুমতি দিন।'
        : 'Microphone access is blocked. Please allow microphone permission in your browser settings.';
    case 'no-speech':
      return isBn
        ? 'কোন শব্দ শনাক্ত হয়নি। মাইক্রোফোনের কাছে এসে আবার স্পষ্ট করে বলুন।'
        : 'No speech was detected. Please speak closer to your microphone and try again.';
    case 'network':
      return isBn
        ? 'ভয়েস রিকগনিশন সার্ভিসের সাথে নেটওয়ার্ক সংযোগ পাওয়া যায়নি।'
        : 'Network error communicating with speech recognition service.';
    case 'audio-capture':
      return isBn
        ? 'কোন মাইক্রোফোন হার্ডওয়্যার পাওয়া যায়নি।'
        : 'No microphone was detected on your device.';
    case 'aborted':
      return isBn
        ? 'ভয়েস সার্চ বাতিল করা হয়েছে।'
        : 'Voice search was cancelled.';
    default:
      return isBn
        ? 'কথা শনাক্ত করা যায়নি। দয়া করে আবার চেষ্টা করুন।'
        : 'Could not recognize speech. Please try again.';
  }
}
