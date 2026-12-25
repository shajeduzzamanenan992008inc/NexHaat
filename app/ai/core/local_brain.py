"""
OMEGA NEXUS PRIME Local Brain Engine (v2)
Provides full offline local LLM execution using an OpenAI-compatible local runtime
(Ollama, LM Studio, vLLM, or LocalAI) with automatic tool-calling and hardware acceleration.
"""

import asyncio
import json
import queue
import threading
import urllib.request
from typing import Dict, Any, List, Optional, Generator

DEFAULT_ENDPOINT = "http://localhost:11434/v1"
OLLAMA_BASE = "http://localhost:11434"

CORE_LOCAL_TOOL_NAMES = {
    "open_app", "computer_settings", "system_diagnostics", "spotify_controller",
    "youtube_video", "web_search", "weather_report", "file_controller",
    "smart_organizer", "desktop_control", "execute_protocol", "reminder",
    "word_document", "pdf_document", "dev_agent", "recall_memory",
    "save_memory", "shutdown_omega", "undo"
}



def convert_schema_to_lowercase(schema: Any) -> Any:
    """Recursively converts uppercase Gemini schema types (e.g. STRING, OBJECT) to lowercase (string, object)."""
    if not isinstance(schema, dict):
        return schema
    res = {}
    for k, v in schema.items():
        if k == "type" and isinstance(v, str):
            res[k] = v.lower()
        elif isinstance(v, dict):
            res[k] = convert_schema_to_lowercase(v)
        elif isinstance(v, list):
            res[k] = [convert_schema_to_lowercase(item) if isinstance(item, dict) else item for item in v]
        else:
            res[k] = v
    return res


class LocalBrain:
    def __init__(self, endpoint: str = DEFAULT_ENDPOINT, default_model: str = "qwen2.5:3b"):
        self.endpoint = endpoint.rstrip("/")
        self.default_model = default_model
        self.enabled = False
        self._cached_models: List[str] = []

    def is_available(self) -> bool:
        """Checks if the local LLM server is up and responding."""
        try:
            req = urllib.request.Request(f"{OLLAMA_BASE}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    self._cached_models = [m.get("name") for m in data.get("models", [])]
                    return True
        except Exception:
            pass
        return False

    def list_installed_models(self) -> List[str]:
        """Returns all downloaded models on the local runtime."""
        self.is_available()
        return self._cached_models

    def pull_model_async(self, model_name: str, progress_callback=None):
        """Pulls a model from the local runtime library in the background."""
        def _pull():
            try:
                url = f"{OLLAMA_BASE}/api/pull"
                payload = json.dumps({"name": model_name}).encode("utf-8")
                req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=1200) as resp:
                    for line in resp:
                        if line:
                            try:
                                chunk = json.loads(line.decode("utf-8"))
                                if progress_callback:
                                    progress_callback(chunk)
                            except Exception:
                                pass
            except Exception as e:
                if progress_callback:
                    progress_callback({"error": str(e)})

        threading.Thread(target=_pull, daemon=True).start()

    def format_tools_for_local(
        self,
        tool_declarations: List[Dict[str, Any]],
        focus_core: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Formats and converts Gemini or OpenAI-style tool declarations into
        strictly compliant OpenAI tools with lowercased JSON schema types.
        If focus_core is True, filters to core desktop operating tools for high precision on 3B/7B models.
        """
        formatted = []
        for t in tool_declarations:
            name = t.get("name") or (t.get("function", {}).get("name") if isinstance(t.get("function"), dict) else None)
            if not name:
                continue
            if focus_core and name not in CORE_LOCAL_TOOL_NAMES:
                continue
            
            # Already formatted OpenAI tool
            if "type" in t and t.get("type") == "function" and "function" in t:
                fn = dict(t["function"])
                if "parameters" in fn:
                    fn["parameters"] = convert_schema_to_lowercase(fn["parameters"])
                formatted.append({"type": "function", "function": fn})
            else:
                desc = t.get("description", "")
                raw_params = t.get("parameters", {"type": "object", "properties": {}})
                params = convert_schema_to_lowercase(raw_params)
                formatted.append({
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": desc,
                        "parameters": params,
                    }
                })
        return formatted

    def generate_chat_stream(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.2,
    ) -> Generator[Dict[str, Any], None, None]:
        """Stream through the registered local provider adapter.

        Network framing belongs to ``providers.llm_openai``; this compatibility
        wrapper only reshapes the provider's text/tool events to OpenAI chunks.
        """
        from app.ai.core.intelligence import router
        from providers import registry, schema

        active_model = model or self.default_model
        provider_id = "openai_compat@ollama"
        rungs = router.router.model_ladder(
            "tool_calling", capability="tools", provider=provider_id,
            local_only=True)
        if not rungs:
            raise RuntimeError("no local provider is available for streaming")
        cfg = {"base_url": self.endpoint, "model": active_model}
        llm = registry.build(provider_id, cfg)
        tool_decls = schema.budget(tools or [], llm.caps.get("max_tools"),
                                   llm.caps.get("max_tool_chars"))
        openai_tools = schema.to_openai(tool_decls) if tool_decls else None
        events: queue.Queue = queue.Queue()
        done = object()

        async def collect():
            async for event in llm.chat(messages, tools=openai_tools, stream=True,
                                        temperature=temperature):
                if event.get("text"):
                    events.put({"choices": [{"delta": {"content": event["text"]},
                                              "finish_reason": None}]})
                calls = event.get("tool_calls") or []
                if calls:
                    events.put({"choices": [{"delta": {"tool_calls": [
                        {"index": i, "id": c.id, "type": "function", "function": {
                            "name": c.name, "arguments": json.dumps(c.args or {})}}
                        for i, c in enumerate(calls)]}, "finish_reason": None}]})
            events.put({"choices": [{"delta": {}, "finish_reason": "stop"}]})

        def worker():
            try:
                asyncio.run(collect())
            except Exception as exc:  # delivered to the generator thread
                events.put(exc)
            finally:
                events.put(done)

        threading.Thread(target=worker, daemon=True,
                         name="local-provider-stream").start()
        while True:
            event = events.get()
            if event is done:
                break
            if isinstance(event, Exception):
                raise event
            yield event

    def chat_complete(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.1,
        focus_core: bool = True,
    ) -> Dict[str, Any]:
        """Non-streaming completion through the shared tool-calling router."""
        active_model = model or self.default_model
        system, turns = _to_brain_turns(messages)
        declarations = _to_declarations(tools, focus_core=focus_core)
        from app.ai.core.tasks.brain import ask

        result = ask(
            system, turns, declarations or None,
            provider="openai_compat@ollama",
            provider_config={"base_url": self.endpoint, "model": active_model},
            local_only=True, temperature=temperature)
        message: Dict[str, Any] = {"role": "assistant",
                                   "content": result.get("text") or None}
        calls = result.get("calls") or []
        if calls:
            message["tool_calls"] = [{
                "id": call.get("id") or f"call_{i}", "type": "function",
                "function": {"name": call["name"],
                             "arguments": json.dumps(call.get("args") or {})}}
                for i, call in enumerate(calls)]
        return {"choices": [{"message": message}]}


def _to_brain_turns(messages: List[Dict[str, Any]]) -> tuple[str, list[dict]]:
    """Convert OpenAI-shaped history to the router's vendor-neutral turns."""
    systems = []
    turns: list[dict] = []
    for message in messages or []:
        role = str(message.get("role") or "user").lower()
        content = message.get("content")
        if role == "system":
            if content:
                systems.append(str(content))
        elif role == "user":
            turns.append({"role": "user", "text": content or ""})
        elif role == "assistant":
            calls = []
            for call in message.get("tool_calls") or []:
                fn = call.get("function") or {}
                raw_args = fn.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except Exception:
                        raw_args = {}
                calls.append({"id": call.get("id") or f"call_{len(calls)}",
                              "name": fn.get("name") or "",
                              "args": raw_args if isinstance(raw_args, dict) else {},
                              "sig": ""})
            turns.append({"role": "model", "text": content or "", "calls": calls})
        elif role == "tool":
            turns.append({"role": "tool", "results": [{
                "id": message.get("tool_call_id") or "",
                "name": message.get("name") or "",
                "result": content or ""}]})
    return "\n\n".join(systems), turns


def _to_declarations(tools: List[Dict[str, Any]] | None,
                     *, focus_core: bool) -> list[dict]:
    """Normalize either tool dialect to plain declarations for brain.ask()."""
    declarations = []
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
            fn = tool["function"]
            declaration = {"name": fn.get("name"),
                           "description": fn.get("description", ""),
                           "parameters": fn.get("parameters") or {"type": "object", "properties": {}}}
        else:
            declaration = tool
        if not declaration.get("name"):
            continue
        if focus_core and declaration["name"] not in CORE_LOCAL_TOOL_NAMES:
            continue
        declarations.append(declaration)
    return declarations


# Global singleton instance
local_brain = LocalBrain()
