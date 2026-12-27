/**
 * API client for the unified NexHaat AI Assistant.
 *
 * Architectural boundary: ALL `/api/v1/ai/*` paths live exclusively in this
 * module under `src/lib/` per repository structural rules. Express auxiliary
 * `/api/gemini/*` endpoints remain clearly separated and never claim authority
 * over Flask marketplace records.
 */

import { getCsrfToken, getFlaskAuthOrigin } from './flaskAuth';
import {
  type AiScope,
  type UnifiedOrderCard,
  type UnifiedPendingAction,
  type UnifiedProductCard,
  type UnifiedPromotionCard,
  type UnifiedShopCard,
  type UnifiedStockSummary,
  type UnifiedToolDescriptor,
  parseSseChunk,
} from './unifiedAiEngine';

interface FlaskEnvelope<T> {
  success: boolean;
  data?: T;
  message?: string;
  error?: { code?: string; message?: string };
}

export interface UnifiedCapabilities {
  flaskAvailable: boolean;
  auxiliaryAvailable: boolean;
  scope: AiScope;
  authenticated: boolean;
  providerConfigured: boolean;
  streaming: boolean;
  toolCount: number;
  models: string[];
  hybridMode?: string;
  creditProtection?: boolean;
  offlineAi?: boolean;
  offlineLanguagesTotal?: number;
  offlineModelsRegistered?: number;
  voiceFirst?: boolean;
}

export interface ServerConversationSummary {
  id: number;
  title: string;
  scope: AiScope;
  language: string;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface ServerMemoryEntry {
  id: number;
  key: string;
  value: string;
  created_at: string;
  updated_at: string;
}

export interface StreamHandlers {
  onStatus?: (label: string) => void;
  onMeta?: (meta: {
    scope: AiScope;
    intent: string;
    language: string;
    rtl?: boolean;
    language_tier?: string;
    is_banglish?: boolean;
    conversation_id: number | string | null;
    session_id?: string | null;
    message_id: number | null;
    provider?: string;
    model?: string | null;
    route_category?: string;
    answer_source?: string;
    reasoning_layer?: string;
    context_used?: boolean;
    references_resolved?: string[];
    knowledge_source?: string | null;
    local_llm_used?: boolean;
    confidence?: number;
    confidence_tier?: 'high' | 'medium' | 'low';
    escalated_to_online?: boolean;
    should_escalate?: boolean;
    escalation_reason?: string | null;
    capability_id?: string;
    runtime?: string;
    cache_hit?: boolean;
    deduplicated?: boolean;
    data_freshness?: string;
    as_of?: string | null;
  }) => void;
  onToolCall?: (tool: string) => void;
  onDelta?: (text: string) => void;
  onProducts?: (items: UnifiedProductCard[]) => void;
  onShops?: (items: UnifiedShopCard[]) => void;
  onStockSummary?: (summary: UnifiedStockSummary) => void;
  onOrders?: (items: UnifiedOrderCard[]) => void;
  onPromotions?: (items: UnifiedPromotionCard[]) => void;
  onConfirmation?: (action: UnifiedPendingAction) => void;
  onFollowUps?: (items: string[]) => void;
  onDone?: (info: { conversation_id: number | string | null; session_id?: string | null; message_id: number | null }) => void;
  onError?: (message: string, code?: string) => void;
}

async function flaskAiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (method !== 'GET' && method !== 'HEAD') {
    try {
      const token = await getCsrfToken();
      if (token) headers.set('X-CSRFToken', token);
    } catch {
      // Proceed cleanly; server enforces CSRF if cookie session exists.
    }
  }
  const response = await fetch(`${getFlaskAuthOrigin()}${path}`, {
    ...init,
    headers,
    credentials: 'include',
  });
  const payload = (await response.json().catch(() => ({}))) as FlaskEnvelope<T>;
  if (!response.ok || !payload.success) {
    throw new Error(payload.error?.message || payload.message || 'Unified AI request failed.');
  }
  return payload.data as T;
}

export async function fetchUnifiedCapabilities(): Promise<UnifiedCapabilities> {
  const fallback: UnifiedCapabilities = {
    flaskAvailable: false,
    auxiliaryAvailable: false,
    scope: 'customer_ai',
    authenticated: false,
    providerConfigured: false,
    streaming: false,
    toolCount: 0,
    models: ['gemini-3.8-flash', 'gemini-4-argon', 'gemini-3.1-flash-lite'],
  };

  const [flaskRes, auxRes] = await Promise.allSettled([
    flaskAiRequest<{
      authenticated: boolean;
      scope: AiScope;
      provider_configured: boolean;
      streaming: boolean;
      tool_count: number;
      hybrid_mode?: string;
      credit_protection?: boolean;
      offline_ai?: boolean;
      offline_languages_total?: number;
      offline_models_registered?: number;
      voice_first?: boolean;
    }>('/api/v1/ai/capabilities'),
    fetch('/api/gemini/capabilities').then(async (r) => {
      if (!r.ok) throw new Error('aux unavailable');
      return (await r.json()) as {
        auxiliaryConfigured?: boolean;
        models?: string[];
      };
    }),
  ]);

  if (flaskRes.status === 'fulfilled' && flaskRes.value) {
    fallback.flaskAvailable = true;
    fallback.authenticated = Boolean(flaskRes.value.authenticated);
    fallback.scope = flaskRes.value.scope || 'customer_ai';
    fallback.providerConfigured = Boolean(flaskRes.value.provider_configured);
    fallback.streaming = Boolean(flaskRes.value.streaming);
    fallback.toolCount = Number(flaskRes.value.tool_count || 0);
    fallback.hybridMode = flaskRes.value.hybrid_mode;
    fallback.creditProtection = Boolean(flaskRes.value.credit_protection);
    fallback.offlineAi = Boolean(flaskRes.value.offline_ai);
    fallback.offlineLanguagesTotal = Number(flaskRes.value.offline_languages_total || 0);
    fallback.offlineModelsRegistered = Number(flaskRes.value.offline_models_registered || 0);
    fallback.voiceFirst = Boolean(flaskRes.value.voice_first);
  }
  if (auxRes.status === 'fulfilled' && auxRes.value) {
    fallback.auxiliaryAvailable = Boolean(auxRes.value.auxiliaryConfigured);
    if (Array.isArray(auxRes.value.models) && auxRes.value.models.length > 0) {
      fallback.models = auxRes.value.models;
    }
  }
  return fallback;
}

export async function sendAvatarChat(payload: {
  message: string;
  prompt: string;
  language: string;
}): Promise<{ ok: boolean; body: Record<string, unknown> }> {
  const res = await fetch(`${getFlaskAuthOrigin()}/api/v1/ai/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  return { ok: res.ok, body };
}

export async function fetchOfflineLanguages(): Promise<{
  total: number;
  languages: Array<Record<string, unknown>>;
  summary?: Record<string, unknown>;
}> {
  return flaskAiRequest('/api/v1/ai/offline/languages');
}

export async function fetchOfflineModels(): Promise<{
  models: Array<Record<string, unknown>>;
  summary?: Record<string, unknown>;
}> {
  return flaskAiRequest('/api/v1/ai/offline/models');
}

export async function fetchAvailableTools(): Promise<UnifiedToolDescriptor[]> {
  const data = await flaskAiRequest<{ tools: UnifiedToolDescriptor[] }>('/api/v1/ai/tools');
  return Array.isArray(data?.tools) ? data.tools : [];
}

export async function listServerConversations(options?: {
  query?: string;
  archived?: boolean;
}): Promise<ServerConversationSummary[]> {
  const params = new URLSearchParams();
  if (options?.query) params.set('q', options.query);
  if (options?.archived) params.set('archived', '1');
  const suffix = params.toString() ? `?${params.toString()}` : '';
  const data = await flaskAiRequest<{ conversations: ServerConversationSummary[] }>(
    `/api/v1/ai/conversations${suffix}`,
  );
  return Array.isArray(data?.conversations) ? data.conversations : [];
}

export async function renameServerConversation(id: number, title: string): Promise<void> {
  await flaskAiRequest(`/api/v1/ai/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });
}

export async function archiveServerConversation(id: number, isArchived: boolean): Promise<void> {
  await flaskAiRequest(`/api/v1/ai/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ is_archived: isArchived }),
  });
}

export async function deleteServerConversation(id: number): Promise<void> {
  await flaskAiRequest(`/api/v1/ai/conversations/${id}`, { method: 'DELETE' });
}

export async function sendMessageFeedback(messageId: number, feedback: 'up' | 'down' | 'none'): Promise<void> {
  await flaskAiRequest(`/api/v1/ai/messages/${messageId}/feedback`, {
    method: 'POST',
    body: JSON.stringify({ feedback }),
  });
}

export async function confirmPendingAction(token: string): Promise<{ ok: boolean; message: string }> {
  return flaskAiRequest(`/api/v1/ai/actions/${encodeURIComponent(token)}/confirm`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

export async function cancelPendingAction(token: string): Promise<{ ok: boolean; message: string }> {
  return flaskAiRequest(`/api/v1/ai/actions/${encodeURIComponent(token)}/cancel`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

export async function listServerMemory(): Promise<ServerMemoryEntry[]> {
  const data = await flaskAiRequest<{ items: ServerMemoryEntry[] }>('/api/v1/ai/memory');
  return Array.isArray(data?.items) ? data.items : [];
}

export async function upsertServerMemory(key: string, value: string): Promise<ServerMemoryEntry> {
  return flaskAiRequest<ServerMemoryEntry>('/api/v1/ai/memory', {
    method: 'POST',
    body: JSON.stringify({ key, value }),
  });
}

export async function deleteServerMemory(id: number): Promise<void> {
  await flaskAiRequest(`/api/v1/ai/memory/${id}`, { method: 'DELETE' });
}

export async function clearServerMemory(): Promise<void> {
  await flaskAiRequest('/api/v1/ai/memory', { method: 'DELETE' });
}

export async function streamFlaskAiChat(
  params: {
    message: string;
    conversationId?: number | null;
    sessionId?: string | null;
    history?: Array<{ role: 'user' | 'assistant'; content: string }>;
    allowOnlineFallback?: boolean;
    saveHistory?: boolean;
    useMemory?: boolean;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<boolean> {
  const headers = new Headers({ 'Content-Type': 'application/json' });
  try {
    const token = await getCsrfToken();
    if (token) headers.set('X-CSRFToken', token);
  } catch {
    // Let Flask respond cleanly if unavailable.
  }

  const boundedHistory = Array.isArray(params.history)
    ? params.history
        .filter((h) => (h.role === 'user' || h.role === 'assistant') && typeof h.content === 'string' && h.content.trim().length > 0)
        .slice(-8)
        .map((h) => ({ role: h.role, content: h.content.slice(0, 1200) }))
    : undefined;

  let response: Response;
  try {
    response = await fetch(`${getFlaskAuthOrigin()}/api/v1/ai/chat/stream`, {
      method: 'POST',
      headers,
      credentials: 'include',
      signal,
      body: JSON.stringify({
        message: params.message,
        conversation_id: params.conversationId ?? undefined,
        session_id: params.sessionId ? params.sessionId.slice(0, 64) : undefined,
        history: boundedHistory && boundedHistory.length > 0 ? boundedHistory : undefined,
        allow_online_fallback: params.allowOnlineFallback ?? true,
        save_history: Boolean(params.saveHistory),
        use_memory: Boolean(params.useMemory),
      }),
    });
  } catch {
    return false;
  }

  if (!response.ok || !response.body) return false;
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('text/event-stream')) return false;

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSseChunk(buffer);
    buffer = parsed.remainder;

    for (const evt of parsed.events) {
      const data = (evt.data ?? {}) as Record<string, unknown>;
      switch (evt.event) {
        case 'status':
          if (typeof data.label === 'string') handlers.onStatus?.(data.label);
          break;
        case 'meta':
          handlers.onMeta?.(data as unknown as Parameters<NonNullable<StreamHandlers['onMeta']>>[0]);
          break;
        case 'tool_call':
          if (typeof data.tool === 'string') handlers.onToolCall?.(data.tool);
          break;
        case 'delta':
          if (typeof data.text === 'string') handlers.onDelta?.(data.text);
          break;
        case 'products':
          if (Array.isArray(data.items)) {
            handlers.onProducts?.(data.items as UnifiedProductCard[]);
          }
          break;
        case 'shops':
          if (Array.isArray(data.items)) {
            handlers.onShops?.(data.items as UnifiedShopCard[]);
          }
          break;
        case 'stock_summary':
          if (data && typeof data === 'object') {
            handlers.onStockSummary?.(data as unknown as UnifiedStockSummary);
          }
          break;
        case 'orders':
          if (Array.isArray(data.items)) {
            handlers.onOrders?.(data.items as UnifiedOrderCard[]);
          }
          break;
        case 'promotions':
          if (Array.isArray(data.items)) {
            handlers.onPromotions?.(data.items as UnifiedPromotionCard[]);
          }
          break;
        case 'confirmation_required':
          handlers.onConfirmation?.(data as unknown as UnifiedPendingAction);
          break;
        case 'follow_ups':
          if (Array.isArray(data.items)) {
            handlers.onFollowUps?.(data.items.filter((x): x is string => typeof x === 'string'));
          }
          break;
        case 'done':
          handlers.onDone?.({
            conversation_id:
              typeof data.conversation_id === 'number' || typeof data.conversation_id === 'string'
                ? data.conversation_id
                : null,
            session_id: typeof data.session_id === 'string' ? data.session_id : null,
            message_id: typeof data.message_id === 'number' ? data.message_id : null,
          });
          break;
        case 'error':
          handlers.onError?.(
            typeof data.message === 'string' ? data.message : 'Unable to generate response.',
            typeof data.code === 'string' ? data.code : undefined,
          );
          break;
        default:
          break;
      }
    }
  }
  return true;
}

export async function callAuxiliaryGeminiChat(params: {
  prompt: string;
  history: Array<{ sender: 'user' | 'assistant'; text: string }>;
  model: string;
  role: 'shopping' | 'chef' | 'seller' | 'qa';
  useSearchGrounding?: boolean;
  useMapsGrounding?: boolean;
  signal?: AbortSignal;
}): Promise<{
  text: string;
  model?: string;
  sources?: Array<{ uri: string; title: string }>;
  places?: Array<{ uri: string; title: string; reviewSnippets?: string[] }>;
}> {
  if (params.useSearchGrounding) {
    const res = await fetch('/api/gemini/search-grounding', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: params.signal,
      body: JSON.stringify({ prompt: params.prompt }),
    });
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    if (!res.ok) {
      throw new Error(typeof data.error === 'string' ? data.error : 'Web search request failed.');
    }
    return {
      text: typeof data.text === 'string' ? data.text.trim() : '',
      sources: Array.isArray(data.sources) ? (data.sources as Array<{ uri: string; title: string }>) : [],
    };
  }
  if (params.useMapsGrounding) {
    const res = await fetch('/api/gemini/maps-grounding', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: params.signal,
      body: JSON.stringify({
        prompt: params.prompt,
        latitude: 23.8103,
        longitude: 90.4125,
      }),
    });
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    if (!res.ok) {
      throw new Error(typeof data.error === 'string' ? data.error : 'Maps request failed.');
    }
    return {
      text: typeof data.text === 'string' ? data.text.trim() : '',
      places: Array.isArray(data.places)
        ? (data.places as Array<{ uri: string; title: string; reviewSnippets?: string[] }>)
        : [],
    };
  }

  const res = await fetch('/api/gemini/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal: params.signal,
    body: JSON.stringify({
      prompt: params.prompt,
      messages: params.history.slice(-40),
      model: params.model,
      role: params.role,
    }),
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    throw new Error(typeof data.error === 'string' ? data.error : 'AI chat service is unavailable.');
  }
  const text =
    typeof data.reply === 'string'
      ? data.reply.trim()
      : typeof data.text === 'string'
        ? data.text.trim()
        : '';
  return { text, model: typeof data.model === 'string' ? data.model : params.model };
}
