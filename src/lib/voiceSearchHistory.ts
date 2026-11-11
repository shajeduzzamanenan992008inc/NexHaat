/**
 * Voice Search History Storage & Management Utilities
 */

export interface VoiceSearchEntry {
  id: string;
  query: string;
  timestamp: number;
  language?: string;
}

export const VOICE_SEARCH_STORAGE_KEY = 'nexhaat_voice_search_history';

export const INITIAL_VOICE_SEARCHES: VoiceSearchEntry[] = [
  { id: 'vsh-1', query: 'Padma Ilish', timestamp: Date.now() - 3600_000 * 2, language: 'en' },
  { id: 'vsh-2', query: 'খাঁটি সরিষার তেল', timestamp: Date.now() - 3600_000 * 6, language: 'bn' },
  { id: 'vsh-3', query: 'Chinigura Rice', timestamp: Date.now() - 3600_000 * 24, language: 'en' },
  { id: 'vsh-4', query: 'সুন্দরবনের মধু', timestamp: Date.now() - 3600_000 * 48, language: 'bn' },
];

/**
 * Loads voice search history from localStorage with fallback to default initial items.
 */
export function loadVoiceSearchHistory(): VoiceSearchEntry[] {
  if (typeof window === 'undefined') return INITIAL_VOICE_SEARCHES;
  try {
    const raw = localStorage.getItem(VOICE_SEARCH_STORAGE_KEY);
    if (!raw) return INITIAL_VOICE_SEARCHES;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return INITIAL_VOICE_SEARCHES;
    
    // Normalize into VoiceSearchEntry format
    return parsed.map((item, index) => {
      if (typeof item === 'string') {
        return {
          id: `vsh-legacy-${index}`,
          query: item.trim(),
          timestamp: Date.now() - index * 60_000,
        };
      }
      return {
        id: item.id || `vsh-${Date.now()}-${index}`,
        query: String(item.query || '').trim(),
        timestamp: typeof item.timestamp === 'number' ? item.timestamp : Date.now(),
        language: item.language,
      };
    }).filter((entry) => entry.query.length > 0);
  } catch {
    return INITIAL_VOICE_SEARCHES;
  }
}

/**
 * Adds a new voice search query to history, deduplicating case-insensitively and limiting to maxItems.
 */
export function addVoiceSearchEntry(
  history: VoiceSearchEntry[],
  newQuery: string,
  options?: { language?: string; maxItems?: number }
): VoiceSearchEntry[] {
  const trimmed = newQuery.trim();
  if (!trimmed) return history;

  const maxItems = options?.maxItems ?? 8;
  const filtered = history.filter((item) => item.query.toLowerCase() !== trimmed.toLowerCase());

  const newEntry: VoiceSearchEntry = {
    id: `vsh-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    query: trimmed,
    timestamp: Date.now(),
    language: options?.language,
  };

  const updated = [newEntry, ...filtered].slice(0, maxItems);

  if (typeof window !== 'undefined') {
    try {
      localStorage.setItem(VOICE_SEARCH_STORAGE_KEY, JSON.stringify(updated));
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }

  return updated;
}

/**
 * Removes a single voice search query from history by query text or entry id.
 */
export function removeVoiceSearchEntry(
  history: VoiceSearchEntry[],
  target: string
): VoiceSearchEntry[] {
  const targetLower = target.toLowerCase();
  const updated = history.filter(
    (item) => item.id !== target && item.query.toLowerCase() !== targetLower
  );

  if (typeof window !== 'undefined') {
    try {
      localStorage.setItem(VOICE_SEARCH_STORAGE_KEY, JSON.stringify(updated));
    } catch {
      // Ignore
    }
  }

  return updated;
}

/**
 * Clears all voice search history from storage.
 */
export function clearVoiceSearchHistory(): VoiceSearchEntry[] {
  if (typeof window !== 'undefined') {
    try {
      localStorage.removeItem(VOICE_SEARCH_STORAGE_KEY);
    } catch {
      // Ignore
    }
  }
  return [];
}

/**
 * Formats a relative timestamp (e.g. "Just now", "2h ago", "Yesterday") in English or Bengali.
 */
export function formatVoiceRelativeTime(timestamp: number, isBn: boolean = false): string {
  const diffMs = Date.now() - timestamp;
  const diffMins = Math.floor(diffMs / 60_000);
  const diffHours = Math.floor(diffMs / 3600_000);
  const diffDays = Math.floor(diffMs / 86400_000);

  if (diffMins < 2) {
    return isBn ? 'এইমাত্র' : 'Just now';
  }
  if (diffMins < 60) {
    return isBn ? `${diffMins} মি. আগে` : `${diffMins}m ago`;
  }
  if (diffHours < 24) {
    return isBn ? `${diffHours} ঘণ্টা আগে` : `${diffHours}h ago`;
  }
  if (diffDays === 1) {
    return isBn ? 'গতকাল' : 'Yesterday';
  }
  return isBn ? `${diffDays} দিন আগে` : `${diffDays}d ago`;
}
