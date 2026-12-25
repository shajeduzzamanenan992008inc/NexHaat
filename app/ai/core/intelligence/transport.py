"""One request interface for every feature that calls a model.

WHAT THIS IS FOR
    A dozen feature modules used to build their own `genai.Client`, keep their
    own model list and walk their own fallbacks. Each one duplicated the same
    decisions — which key, which model, what happens on quota, what happens on
    an empty answer — and each one could disagree with the rest. This module is
    the single place those decisions are made for feature work.

    It is **not** a second brain. It does not choose tools, permissions or
    providers beyond the ladder `core.gemini` already owns; it calls that ladder
    and normalises the result. `core.gemini.call` is the transport: cooldowns,
    provider rungs, the side-car provider and model failover live there.

TRANSPORTS THAT STAY SPECIALISED
    Live audio (Gemini Live), streaming and inline audio recordings cannot be
    expressed as one request/response. Those modules use `client()` below to
    obtain a configured client instead of building one, so the key, timeout and
    SDK version still come from one place, while the streaming code stays where
    it is. That is a documented exception, not a parallel ladder.

USAGE
    from core.intelligence import transport

    raw = transport.text(prompt, system="You are terse.", tier="fast")
    data = transport.as_json(prompt, tier="smart", default=None)
    reply = transport.generate([prompt, image_part])   # multimodal, one shot
"""
from __future__ import annotations

from typing import Any
from types import SimpleNamespace

__all__ = ["text", "chat", "as_json", "generate", "client", "model",
           "available", "reason", "openai_compatible_client"]


def _gemini():
    from app.ai.core import gemini
    return gemini


def _tier(tier: str) -> str:
    g = _gemini()
    value = str(tier or "").strip()
    if value in (g.FAST, g.SMART, g.SEARCH):
        return value
    low = value.lower()
    if low in (g.FAST, g.SMART, g.SEARCH):
        return low
    return g.SMART


def _config(system: str = "", temperature: float | None = None,
            json_mode: bool = False, max_tokens: int | None = None,
            extra: dict | None = None) -> dict | None:
    cfg: dict[str, Any] = {}
    if max_tokens:
        cfg["max_output_tokens"] = int(max_tokens)
    if system:
        cfg["system_instruction"] = str(system)
    if temperature is not None:
        cfg["temperature"] = float(temperature)
    if json_mode:
        cfg["response_mime_type"] = "application/json"
    if extra:
        cfg.update(extra)
    return cfg or None


def generate(contents, *, system: str = "", tier: str = "smart",
             temperature: float | None = None, timeout_ms: int | None = None,
             json_mode: bool = False, max_tokens: int | None = None,
             provider: str = "") -> dict:
    """One routed generation. Returns ok/text/error; never raises.

    `contents` is anything `core.gemini.call` accepts: a string, a list of SDK
    parts (inline images/audio included) or a structured conversation. That is
    what lets a vision feature use this instead of its own client.
    """
    try:
        g = _gemini()
        kwargs: dict[str, Any] = dict(tier=_tier(tier), config=_config(
            system, temperature, json_mode, max_tokens))
        if timeout_ms:
            kwargs["timeout_ms"] = int(timeout_ms)
        if provider:
            kwargs["provider"] = str(provider)
        response = g.call(contents, **kwargs)
        if response is None:
            return dict(ok=False, text="", error=reason() or
                        "no configured model answered the request")
        raw = getattr(response, "text", "") or ""
        if not str(raw).strip():
            return dict(ok=False, text="", error="the model returned an empty answer")
        return dict(ok=True, text=str(raw), error="")
    except Exception as e:                                    # noqa: BLE001
        return dict(ok=False, text="", error=f"{type(e).__name__}: {e}")


def text(contents, *, system: str = "", tier: str = "smart",
         temperature: float | None = None, timeout_ms: int | None = None,
         max_tokens: int | None = None, provider: str = "") -> str:
    """`generate`, reduced to the reply text. "" when nothing answered."""
    return generate(contents, system=system, tier=tier, temperature=temperature,
                    timeout_ms=timeout_ms, max_tokens=max_tokens,
                    provider=provider)["text"]


def chat(history, *, system: str = "", tier: str = "smart",
         temperature: float | None = None, timeout_ms: int | None = None) -> str:
    """A multi-turn history (role/content dicts) sent as one conversation."""
    contents = []
    for msg in history or []:
        if not isinstance(msg, dict) or msg.get("role") == "system":
            continue
        role = "user" if msg.get("role") == "user" else "model"
        contents.append({"role": role,
                         "parts": [{"text": str(msg.get("content") or "")}]})
    if not contents:
        return ""
    return text(contents, system=system, tier=tier, temperature=temperature,
                timeout_ms=timeout_ms)


def as_json(contents, *, system: str = "", tier: str = "smart",
            temperature: float | None = None, timeout_ms: int | None = None,
            default: Any = None, max_tokens: int | None = None,
            provider: str = "") -> Any:
    """`text`, parsed as JSON with the project's tolerant parser."""
    try:
        g = _gemini()
        raw = text(contents, system=system, tier=tier, temperature=temperature,
                   timeout_ms=timeout_ms, max_tokens=max_tokens,
                   provider=provider)
        if not raw:
            return default
        return g.parse_json(raw, default=default)
    except Exception:                                         # noqa: BLE001
        return default


def client(*, timeout_ms: int | None = None, key: str = "",
           api_version: str = ""):
    """A configured SDK client for a transport that cannot be one-shot.

    Raises RuntimeError when no key is configured, because a caller that needs
    this cannot do its job without one and must report that honestly.
    """
    g = _gemini()
    resolved = key or g.api_key()
    if not resolved:
        raise RuntimeError("no Gemini API key is configured")
    return g.client(timeout_ms=int(timeout_ms or g.DEFAULT_TIMEOUT_MS), key=resolved,
                    api_version=api_version)


class _RoutedModel:
    """Small compatibility surface for old `model.generate_content()` callers.

    It preserves the response object's `.text` shape while routing every
    generation through `core.gemini`; it does not own a provider client.
    """

    def __init__(self, tier: str, timeout_ms: int):
        self.tier = _tier(tier)
        self.timeout_ms = int(timeout_ms)

    def generate_content(self, contents, **kwargs):
        response = _gemini().call(
            contents,
            tier=self.tier,
            timeout_ms=self.timeout_ms,
            config=kwargs.get("config"),
        )
        if response is None:
            raise RuntimeError(reason() or "no configured model answered the request")
        return response


def model(tier: str = "smart", *, timeout_ms: int = 60_000):
    """Return the routed compatibility model used by older engine surfaces."""
    return _RoutedModel(tier, timeout_ms)


class _OpenAICompletions:
    """Compatibility facade for legacy chat.completions.create call sites.

    It owns no API key, SDK client, fallback ladder, or network transport.
    Calls enter the application's canonical intelligence router.
    """

    def __init__(self, provider: str):
        self.provider = str(provider or "")

    def create(self, *, messages, model: str = "", temperature=None,
               max_tokens=None, timeout=None, **_ignored):
        from app.ai.core import intelligence as ai

        messages = [m for m in (messages or []) if isinstance(m, dict)]
        systems = [str(m.get("content") or "") for m in messages
                   if m.get("role") == "system"]
        history = [{"role": m.get("role") or "user",
                    "content": str(m.get("content") or "")}
                   for m in messages if m.get("role") != "system"]
        prompt = "\n".join(f"{m['role']}: {m['content']}" for m in history)
        config = {}
        if systems:
            config["system_instruction"] = "\n".join(systems)
        if temperature is not None:
            config["temperature"] = float(temperature)
        if max_tokens is not None:
            config["max_output_tokens"] = int(max_tokens)
        if model:
            config["provider_model"] = str(model)
        result = ai.ask(prompt, task="reasoning", provider=self.provider,
                        timeout_ms=max(1000, int(float(timeout or 60) * 1000)),
                        config=config or None)
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "the shared model router returned no answer")
        message = SimpleNamespace(content=str(result.get("text") or ""), role="assistant",
                                  tool_calls=None)
        choice = SimpleNamespace(message=message, finish_reason="stop", index=0)
        return SimpleNamespace(choices=[choice], usage=None, model=str(model or ""))


class _OpenAIChat:
    def __init__(self, provider: str):
        self.completions = _OpenAICompletions(provider)


class _OpenAICompatibleClient:
    def __init__(self, provider: str):
        self.chat = _OpenAIChat(provider)


def openai_compatible_client(provider: str = "openai_compat@groq"):
    """Legacy `.chat.completions.create` shape, routed through `core.gemini`."""
    return _OpenAICompatibleClient(provider)


def available() -> dict:
    """Whether a model could answer right now, and why not when it could not."""
    try:
        g = _gemini()
        if g.api_key():
            return dict(ok=True, detail="Gemini is configured")
        pid, _first = g._provider_settings()
        if pid:
            return dict(ok=True, detail=f"the configured provider '{pid}' can answer")
        return dict(ok=False, detail="no model provider is configured")
    except Exception as e:                                    # noqa: BLE001
        return dict(ok=False, detail=f"{type(e).__name__}: {e}")


def reason() -> str:
    """A sentence explaining why nothing answered, for an honest error field."""
    try:
        g = _gemini()
        if not g.api_key():
            pid, _ = g._provider_settings()
            if not pid:
                return "no Gemini API key and no other provider are configured"
        return "every model on the ladder failed; see the [Gemini] log lines above"
    except Exception:                                         # noqa: BLE001
        return "the model transport is unavailable"
