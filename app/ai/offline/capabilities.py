"""Offline SpeechIntelligenceEngine, DocumentIntelligenceEngine,
WorkflowAutomationEngine, LocalModelRegistry, and ResourceManager.

Pure stdlib with strict honesty about installed vs optional models/libraries,
zero auto-downloads, CPU-only defaults, and bounded file/resource guards.
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import re
import threading
import time
from dataclasses import dataclass

from .languages import TranslationEngine

MAX_TEXT_DOC_BYTES = 512 * 1024  # 512 KB bounded offline analysis
MAX_CSV_ROWS = 500
MAX_CSV_COLUMNS = 32


@dataclass(frozen=True)
class LocalModelSpec:
    model_id: str
    name: str
    version: str
    tasks: tuple[str, ...]
    languages: tuple[str, ...]
    runtime: str
    min_ram_mb: int
    gpu_required: bool
    license: str
    download_source: str
    status: str  # "built_in" | "browser_native" | "optional_not_installed"

    def to_public_dict(self) -> dict:
        """Public metadata only — never exposes server filesystem paths."""
        return {
            "model_id": self.model_id,
            "name": self.name,
            "version": self.version,
            "tasks": list(self.tasks),
            "languages": list(self.languages),
            "runtime": self.runtime,
            "min_ram_mb": self.min_ram_mb,
            "gpu_required": self.gpu_required,
            "license": self.license,
            "download_source": self.download_source,
            "status": self.status,
            "offline_available": self.status == "built_in",
            "auto_download": False,
        }


class LocalModelRegistry:
    """CPU-only local model capability registry (zero auto-download, zero paid calls)."""

    def __init__(self):
        self._models: tuple[LocalModelSpec, ...] = (
            LocalModelSpec(
                model_id="nexhaat-offline-rules-v1",
                name="NexHaat Deterministic NLU & Knowledge Engine",
                version="1.0.0",
                tasks=("intent_recognition", "nlu", "fuzzy_search", "knowledge_faq", "math_discount", "phrase_translation"),
                languages=("en", "bn", "banglish", "hi"),
                runtime="python_stdlib_cpu",
                min_ram_mb=32,
                gpu_required=False,
                license="Repository License",
                download_source="bundled",
                status="built_in",
            ),
            LocalModelSpec(
                model_id="browser-web-speech-stt",
                name="Browser Web Speech Recognition (STT)",
                version="browser_api",
                tasks=("speech_to_text", "dictation"),
                languages=("en-US", "bn-BD", "hi-IN", "ar-SA"),
                runtime="browser_native",
                min_ram_mb=0,
                gpu_required=False,
                license="Browser Platform API",
                download_source="none_required",
                status="browser_native",
            ),
            LocalModelSpec(
                model_id="browser-speech-synthesis-tts",
                name="Browser SpeechSynthesis (TTS)",
                version="browser_api",
                tasks=("text_to_speech", "read_aloud"),
                languages=("en-US", "bn-BD", "hi-IN", "ar-SA"),
                runtime="browser_native",
                min_ram_mb=0,
                gpu_required=False,
                license="Browser Platform API",
                download_source="none_required",
                status="browser_native",
            ),
            LocalModelSpec(
                model_id="optional-whisper-small-cpu",
                name="faster-whisper / whisper.cpp (small, int8 CPU)",
                version="optional",
                tasks=("offline_speech_to_text", "multilingual_transcription"),
                languages=("50+_languages",),
                runtime="cpu_int8",
                min_ram_mb=1024,
                gpu_required=False,
                license="MIT",
                download_source="manual_owner_provision",
                status="optional_not_installed",
            ),
            LocalModelSpec(
                model_id="optional-piper-tts-cpu",
                name="Piper TTS (ONNX CPU voices)",
                version="optional",
                tasks=("offline_text_to_speech",),
                languages=("en", "bn_if_voice_pack_available"),
                runtime="onnx_cpu",
                min_ram_mb=256,
                gpu_required=False,
                license="MIT",
                download_source="manual_owner_provision",
                status="optional_not_installed",
            ),
            LocalModelSpec(
                model_id="optional-tesseract-ocr",
                name="Tesseract OCR (ben+eng)",
                version="optional",
                tasks=("ocr", "label_reading", "screenshot_text"),
                languages=("en", "bn"),
                runtime="cpu_native",
                min_ram_mb=256,
                gpu_required=False,
                license="Apache-2.0",
                download_source="manual_owner_provision",
                status="optional_not_installed",
            ),
            LocalModelSpec(
                model_id="optional-argos-or-nllb",
                name="Argos Translate / CTranslate2 NLLB-200 distilled",
                version="optional",
                tasks=("offline_translation",),
                languages=("50+_languages",),
                runtime="cpu_int8",
                min_ram_mb=1536,
                gpu_required=False,
                license="MIT / CC-BY-NC-4.0 (verify before commercial use)",
                download_source="manual_owner_provision",
                status="optional_not_installed",
            ),
        )

    def list_models(self) -> list[dict]:
        return [m.to_public_dict() for m in self._models]

    def probe_local_llm_runtime(self, *, timeout_seconds: float = 0.35) -> dict:
        """Honest, non-secret probe for optional local GGUF or Ollama runtimes.

        Never auto-downloads models, never executes arbitrary binaries, and never
        exposes server filesystem paths in its returned payload.
        """
        import os
        import urllib.request
        from pathlib import Path

        repo_root = Path(__file__).resolve().parents[3]
        env_model = os.environ.get("NEXHAAT_LOCAL_LLM_MODEL_PATH", "").strip()
        env_bin = os.environ.get("NEXHAAT_LOCAL_LLM_BIN", "").strip()
        model_candidates = [
            Path(env_model) if env_model else None,
            repo_root / "models" / "LFM2.5-2.6B-QAD-Q4_0.gguf",
        ]
        models_dir = repo_root / "models"
        gguf_found = any(p is not None and p.is_file() for p in model_candidates)
        if not gguf_found and models_dir.is_dir():
            gguf_found = any(models_dir.glob("*.gguf"))

        bin_candidates = [
            Path(env_bin) if env_bin else None,
            repo_root / "bin" / "llama" / "llama-server",
            repo_root / "bin" / "llama" / "llama-server.exe",
        ]
        llama_bin_found = any(p is not None and p.is_file() for p in bin_candidates)

        ollama_host = os.environ.get("OLLAMA_HOST", "").strip()
        ollama_reachable = False
        ollama_models_count = 0
        if ollama_host:
            safe_host = ollama_host.rstrip("/")
            if safe_host.startswith(("http://127.0.0.1", "http://localhost")):
                try:
                    req = urllib.request.Request(f"{safe_host}/api/tags", method="GET")
                    with urllib.request.urlopen(req, timeout=max(0.1, min(timeout_seconds, 1.5))) as resp:
                        if 200 <= resp.status < 300:
                            payload = json.loads(resp.read(65536).decode("utf-8", errors="ignore"))
                            models = payload.get("models") if isinstance(payload, dict) else []
                            if isinstance(models, list):
                                ollama_models_count = len(models)
                                ollama_reachable = True
                except Exception:
                    ollama_reachable = False

        available = bool((gguf_found and llama_bin_found) or (ollama_reachable and ollama_models_count > 0))
        if available:
            provider = "ollama" if (ollama_reachable and ollama_models_count > 0) else "llama_cpp_local"
            reason = "local_llm_runtime_detected"
        elif gguf_found and not llama_bin_found:
            provider = "none"
            reason = "model_file_found_but_inference_binary_missing"
        elif llama_bin_found and not gguf_found:
            provider = "none"
            reason = "inference_binary_found_but_model_file_missing"
        elif ollama_reachable and ollama_models_count == 0:
            provider = "none"
            reason = "ollama_reachable_no_models_installed"
        else:
            provider = "none"
            reason = "no_local_llm_model_installed"

        return {
            "available": available,
            "provider": provider,
            "gguf_model_present": gguf_found,
            "llama_server_binary_present": llama_bin_found,
            "dependency_available": bool(llama_bin_found or ollama_reachable),
            "model_loaded": False,
            "inference_verified": False,
            "ollama_configured": bool(ollama_host),
            "ollama_reachable": ollama_reachable,
            "ollama_models_count": ollama_models_count,
            "auto_download": False,
            "reason": reason,
        }

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for m in self._models:
            counts[m.status] = counts.get(m.status, 0) + 1
        return {
            "total_registered": len(self._models),
            "counts": counts,
            "gpu_required": False,
            "auto_download_enabled": False,
            "local_llm": self.probe_local_llm_runtime(),
        }


@dataclass
class OfflineCapabilitySpec:
    """Declared metadata and live health state for one offline AI capability."""

    capability_id: str
    description: str
    supported_intents: tuple[str, ...]
    required_db_models: tuple[str, ...]
    required_dependencies: tuple[str, ...]
    required_local_models: tuple[str, ...]
    auth_required: bool
    permission_requirements: tuple[str, ...]
    timeout_seconds: float
    mechanism: str = "deterministic"  # "deterministic" | "local_llm" | "hybrid_policy"
    test_status: str = "not_tested"  # "not_tested" | "passed" | "failed"
    availability_status: str = "not_verified"  # "ready" | "degraded" | "unavailable" | "not_verified"
    last_success_at: str | None = None
    last_failure_at: str | None = None
    last_failure_reason: str | None = None
    execution_count: int = 0
    failure_count: int = 0

    def to_public_dict(self) -> dict:
        # Never report "ready" unless an actual execution test has passed.
        effective_status = self.availability_status
        if effective_status == "ready" and self.test_status != "passed":
            effective_status = "not_verified"
        return {
            "capability_id": self.capability_id,
            "description": self.description,
            "mechanism": self.mechanism,
            "supported_intents": list(self.supported_intents),
            "required_db_models": list(self.required_db_models),
            "required_dependencies": list(self.required_dependencies),
            "required_local_models": list(self.required_local_models),
            "auth_required": self.auth_required,
            "permission_requirements": list(self.permission_requirements),
            "timeout_seconds": self.timeout_seconds,
            "test_status": self.test_status,
            "availability_status": effective_status,
            "last_success_at": self.last_success_at,
            "last_failure_at": self.last_failure_at,
            "last_failure_reason": self.last_failure_reason,
            "execution_count": self.execution_count,
            "failure_count": self.failure_count,
        }


class OfflineCapabilityRegistry:
    """Authoritative registry tracking real execution status of offline capabilities."""

    def __init__(self):
        self._lock = threading.Lock()
        self._capabilities: dict[str, OfflineCapabilitySpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        defaults = (
            OfflineCapabilitySpec(
                capability_id="offline.intent_nlu",
                description="Multilingual (EN/BN/Banglish/HI) intent detection, budget parsing, and prompt-injection guardrail.",
                supported_intents=("product_search", "product_compare", "stock_query", "shop_query", "order_lookup", "promotions_query", "store_policy", "faq_query", "calculation", "translation_request", "blocked_injection"),
                required_db_models=(),
                required_dependencies=("python_stdlib",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public",),
                timeout_seconds=1.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.product_intelligence",
                description="Deterministic product search, budget filtering, cheapest sorting, variant availability, and comparison.",
                supported_intents=("product_search", "product_compare"),
                required_db_models=("Product", "ProductVariant", "Category", "Review", "SellerProfile"),
                required_dependencies=("marketplace_db_adapter",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public_approved_catalog",),
                timeout_seconds=4.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.inventory_intelligence",
                description="Public product availability & out-of-stock listing plus RBAC-scoped seller/admin stock summaries.",
                supported_intents=("stock_query", "seller_stock_report", "admin_inventory"),
                required_db_models=("Product", "ProductVariant", "Category"),
                required_dependencies=("marketplace_db_adapter",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public_for_catalog_availability", "seller_or_admin_for_private_reports"),
                timeout_seconds=4.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.shop_intelligence",
                description="Approved store directory lookup by store name or product keyword (e.g. 'which shop sells rice').",
                supported_intents=("shop_query",),
                required_db_models=("SellerProfile", "Product", "Category", "Review"),
                required_dependencies=("marketplace_db_adapter",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public_approved_stores",),
                timeout_seconds=4.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.order_intelligence",
                description="Ownership-scoped customer order lookup, order tracking, and delivery status timeline.",
                supported_intents=("order_lookup",),
                required_db_models=("Order", "OrderItem", "OrderEvent"),
                required_dependencies=("marketplace_db_adapter",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=True,
                permission_requirements=("authenticated_owner_or_admin",),
                timeout_seconds=4.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.promotions_intelligence",
                description="Active coupon codes, promotional discounts, and minimum spend conditions.",
                supported_intents=("promotions_query",),
                required_db_models=("PromotionCode",),
                required_dependencies=("marketplace_db_adapter",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public_active_promotions",),
                timeout_seconds=3.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.faq_and_policy",
                description="Verified local FAQ knowledge base and store return/delivery policy lookup.",
                supported_intents=("faq_query", "store_policy"),
                required_db_models=("AppSetting",),
                required_dependencies=("python_stdlib",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public",),
                timeout_seconds=2.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.math_and_discount",
                description="Safe AST-based arithmetic and percentage/discount calculator (no eval).",
                supported_intents=("calculation",),
                required_db_models=(),
                required_dependencies=("python_stdlib",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public",),
                timeout_seconds=1.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.phrase_translation",
                description="Offline commerce phrase translation (EN/BN/HI) with honest fallback for unsupported languages.",
                supported_intents=("translation_request",),
                required_db_models=(),
                required_dependencies=("python_stdlib",),
                required_local_models=("nexhaat-offline-rules-v1",),
                auth_required=False,
                permission_requirements=("public",),
                timeout_seconds=1.0,
            ),
            OfflineCapabilitySpec(
                capability_id="offline.local_llm",
                description="Optional local LLM inference (llama.cpp GGUF or Ollama) for natural-language generation when installed.",
                supported_intents=("general_query",),
                required_db_models=(),
                required_dependencies=("local_llm_runtime",),
                required_local_models=("optional-local-gguf-or-ollama",),
                auth_required=False,
                permission_requirements=("public",),
                timeout_seconds=30.0,
                mechanism="local_llm",
                availability_status="unavailable",
            ),
        )
        for spec in defaults:
            self._capabilities[spec.capability_id] = spec

    def list_capabilities(self) -> list[dict]:
        with self._lock:
            return [spec.to_public_dict() for spec in self._capabilities.values()]

    def get(self, capability_id: str) -> OfflineCapabilitySpec | None:
        with self._lock:
            return self._capabilities.get(capability_id)

    def _now_iso(self) -> str:
        from datetime import UTC, datetime

        return datetime.now(UTC).isoformat()

    def _sanitize_reason(self, reason: str | None) -> str | None:
        if not reason:
            return None
        clean = re.sub(r"[\r\n\t]+", " ", str(reason)).strip()[:160]
        clean = re.sub(r"(/[\w./-]+|[A-Za-z]:\\[\w.\\-]+)", "[redacted_path]", clean)
        clean = re.sub(r"(?i)(password|secret|token|api[_-]?key)\s*[:=]\s*\S+", r"\1=[redacted]", clean)
        return clean

    def record_success(self, capability_id: str) -> None:
        with self._lock:
            spec = self._capabilities.get(capability_id)
            if not spec:
                return
            spec.execution_count += 1
            spec.last_success_at = self._now_iso()
            spec.test_status = "passed"
            spec.availability_status = "ready"
            spec.last_failure_reason = None

    def record_failure(self, capability_id: str, reason: str, *, unavailable: bool = False) -> None:
        with self._lock:
            spec = self._capabilities.get(capability_id)
            if not spec:
                return
            spec.execution_count += 1
            spec.failure_count += 1
            spec.last_failure_at = self._now_iso()
            spec.last_failure_reason = self._sanitize_reason(reason)
            spec.test_status = "failed"
            spec.availability_status = "unavailable" if unavailable else "degraded"

    def set_availability(self, capability_id: str, *, status: str, reason: str | None = None) -> None:
        if status not in {"ready", "degraded", "unavailable", "not_verified"}:
            return
        with self._lock:
            spec = self._capabilities.get(capability_id)
            if not spec:
                return
            if status == "ready" and spec.test_status != "passed":
                spec.availability_status = "not_verified"
            else:
                spec.availability_status = status
            if reason is not None:
                spec.last_failure_reason = self._sanitize_reason(reason)

    def summary(self) -> dict:
        caps = self.list_capabilities()
        return {
            "total_capabilities": len(caps),
            "ready_count": sum(1 for c in caps if c["availability_status"] == "ready"),
            "degraded_count": sum(1 for c in caps if c["availability_status"] == "degraded"),
            "unavailable_count": sum(1 for c in caps if c["availability_status"] == "unavailable"),
            "not_verified_count": sum(1 for c in caps if c["availability_status"] == "not_verified"),
        }


class SpeechIntelligenceEngine:
    """STT/TTS capability reporter and transcript normalizer (digits, currency, punctuation)."""

    def __init__(self, translator: TranslationEngine | None = None):
        self.translator = translator or TranslationEngine()

    def capabilities(self) -> dict:
        return {
            "server_offline_stt_installed": False,
            "server_offline_tts_installed": False,
            "browser_stt_supported_client_side": True,
            "browser_tts_supported_client_side": True,
            "true_full_duplex_supported": False,
            "barge_in_stop_supported": True,
            "note": (
                "Voice input and read-aloud run via browser-native Web Speech / SpeechSynthesis "
                "when supported. Server-side offline Whisper/Piper models are optional and not "
                "installed in this environment."
            ),
        }

    def normalize_transcript(self, raw_transcript: str, *, language_hint: str | None = None) -> dict:
        raw = str(raw_transcript or "").strip()[:1200]
        if not raw:
            return {"ok": False, "text": "", "language": "en", "error": "Empty transcript."}
        detected = self.translator.detect_language(raw, preferred_language=language_hint)
        text = self.translator.normalize_unicode_and_digits(raw)
        if detected.code == "bn" and not detected.is_banglish:
            text = self.translator.normalize_bengali(text)
        # Normalize spoken currency words to standard forms
        text = re.sub(r"(?i)\b(?:bdt|tk|taka)\s*(\d)", r"BDT \1", text)
        text = re.sub(r"\s+", " ", text).strip()
        # Basic punctuation restoration when missing terminal punctuation
        if text and text[-1] not in ".?!।":
            is_question = bool(re.match(r"(?i)^(?:what|where|when|how|which|who|can|do|is|are|show|কত|কোথায়|কোথায়|কি|কী|কেন|কখন|কোন)", text))
            text += ("?" if is_question else ("।" if detected.code == "bn" and not detected.is_banglish else "."))
        return {
            "ok": True,
            "text": text,
            "language": detected.code,
            "is_banglish": detected.is_banglish,
            "rtl": detected.rtl,
            "offline": True,
        }


class DocumentIntelligenceEngine:
    """Bounded offline TXT/CSV/JSON analysis + honest capability report for OCR/PDF/DOCX/QR."""

    def capabilities(self) -> dict:
        return {
            "txt_analysis": True,
            "csv_analysis": True,
            "json_analysis": True,
            "pdf_extraction": False,
            "docx_extraction": False,
            "image_ocr": False,
            "barcode_qr": False,
            "audio_transcription_server": False,
            "max_text_bytes": MAX_TEXT_DOC_BYTES,
            "max_csv_rows": MAX_CSV_ROWS,
            "note": (
                "TXT, CSV, and JSON analysis run offline using Python stdlib. PDF, DOCX, OCR, "
                "barcode/QR, and server audio transcription require optional local libraries "
                "(e.g. pypdf, python-docx, Tesseract, faster-whisper) that are not installed."
            ),
        }

    def analyze_text_payload(self, content: str, *, kind: str = "txt", filename: str = "document.txt") -> dict:
        raw = str(content or "")
        size_bytes = len(raw.encode("utf-8"))
        if size_bytes == 0:
            return {"ok": False, "error": "Document content is empty."}
        if size_bytes > MAX_TEXT_DOC_BYTES:
            return {"ok": False, "error": f"Document exceeds the {MAX_TEXT_DOC_BYTES // 1024} KB offline analysis limit."}

        clean_kind = str(kind or "txt").strip().lower().lstrip(".")
        safe_name = re.sub(r"[^a-zA-Z0-9._\- ]", "_", str(filename or "document"))[:80]

        if clean_kind in {"pdf", "docx", "png", "jpg", "jpeg", "webp", "wav", "mp3", "webm"}:
            return {
                "ok": False,
                "unsupported_offline": True,
                "kind": clean_kind,
                "error": (
                    f"Offline server parsing for .{clean_kind} is unavailable because optional "
                    "local extraction libraries are not installed."
                ),
            }

        if clean_kind == "csv":
            reader = csv.reader(io.StringIO(raw))
            rows = []
            for idx, row in enumerate(reader):
                if idx > MAX_CSV_ROWS:
                    break
                rows.append([cell[:120] for cell in row[:MAX_CSV_COLUMNS]])
            if not rows:
                return {"ok": False, "error": "No CSV rows found."}
            headers = rows[0]
            data_rows = rows[1:]
            numeric_summary: dict[str, dict[str, float]] = {}
            for col_idx, header in enumerate(headers):
                nums = []
                for r in data_rows:
                    if col_idx >= len(r):
                        continue
                    cleaned_val = r[col_idx].replace(",", "").strip()
                    try:
                        nums.append(float(cleaned_val))
                    except ValueError:
                        continue
                if nums and len(nums) >= max(1, len(data_rows) // 2):
                    numeric_summary[header or f"col_{col_idx + 1}"] = {
                        "count": len(nums),
                        "min": round(min(nums), 2),
                        "max": round(max(nums), 2),
                        "sum": round(sum(nums), 2),
                        "avg": round(sum(nums) / len(nums), 2),
                    }
            return {
                "ok": True,
                "kind": "csv",
                "filename": safe_name,
                "column_count": len(headers),
                "headers": headers[:20],
                "row_count": len(data_rows),
                "truncated": len(data_rows) >= MAX_CSV_ROWS,
                "numeric_summary": numeric_summary,
                "offline": True,
            }

        if clean_kind == "json":
            try:
                parsed = json.loads(raw)
            except ValueError:
                return {"ok": False, "error": "Invalid JSON document."}
            summary: dict = {"ok": True, "kind": "json", "filename": safe_name, "offline": True}
            if isinstance(parsed, dict):
                summary["structure"] = "object"
                summary["key_count"] = len(parsed)
                summary["keys"] = [str(k)[:60] for k in list(parsed.keys())[:25]]
            elif isinstance(parsed, list):
                summary["structure"] = "array"
                summary["item_count"] = len(parsed)
            else:
                summary["structure"] = type(parsed).__name__
            return summary

        # Plain text summary
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        words = raw.split()
        preview = " ".join(lines[:3])[:320]
        return {
            "ok": True,
            "kind": "txt",
            "filename": safe_name,
            "size_bytes": size_bytes,
            "line_count": len(lines),
            "word_count": len(words),
            "preview": preview,
            "offline": True,
        }


class WorkflowAutomationEngine:
    """Permission-aware workflow planner with idempotency keys (never executes raw SQL)."""

    _READ_ONLY_WORKFLOWS = frozenset({
        "product_search", "product_compare", "inventory_report", "shop_summary",
        "order_tracking", "support_ticket_lookup", "seller_summary", "admin_summary",
        "document_summary", "csv_analysis",
    })
    _WRITE_WORKFLOWS = frozenset({"cart_mutate", "support_ticket_create"})
    _PRIVILEGED_ROLES = {
        "inventory_report": frozenset({"seller", "admin", "super_admin"}),
        "seller_summary": frozenset({"seller", "admin", "super_admin"}),
        "admin_summary": frozenset({"admin", "super_admin"}),
    }

    def plan_workflow(self, *, workflow_type: str, user_role: str = "guest", payload_hint: str = "") -> dict:
        wf = str(workflow_type or "").strip().lower()
        role = str(user_role or "guest").strip().lower()
        if wf not in self._READ_ONLY_WORKFLOWS and wf not in self._WRITE_WORKFLOWS:
            return {"ok": False, "error": "Unsupported workflow type."}
        allowed_roles = self._PRIVILEGED_ROLES.get(wf)
        if allowed_roles is not None and role not in allowed_roles:
            return {
                "ok": False,
                "permission_denied": True,
                "workflow": wf,
                "error": f"Role '{role}' is not authorized to run '{wf}'.",
            }
        requires_confirmation = wf in self._WRITE_WORKFLOWS
        idempotency_key = hashlib.sha256(f"wf-v1|{wf}|{role}|{payload_hint[:200]}".encode()).hexdigest()[:24]
        return {
            "ok": True,
            "workflow": wf,
            "role": role,
            "read_only": not requires_confirmation,
            "requires_confirmation": requires_confirmation,
            "idempotency_key": idempotency_key,
            "uses_raw_sql": False,
        }


class ResourceManager:
    """Thread-safe CPU/concurrency guard preventing overload during local inference."""

    def __init__(self, *, max_concurrent: int = 4, default_timeout_seconds: float = 8.0):
        self.max_concurrent = max(1, int(max_concurrent))
        self.default_timeout_seconds = max(0.5, float(default_timeout_seconds))
        self._sem = threading.BoundedSemaphore(self.max_concurrent)
        self._lock = threading.Lock()
        self._active = 0
        self._rejected = 0

    def acquire(self, *, timeout: float = 0.05) -> bool:
        ok = self._sem.acquire(timeout=max(0.0, float(timeout)))
        with self._lock:
            if ok:
                self._active += 1
            else:
                self._rejected += 1
        return ok

    def release(self) -> None:
        with self._lock:
            if self._active > 0:
                self._active -= 1
        with contextlib.suppress(ValueError):
            self._sem.release()

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "max_concurrent": self.max_concurrent,
                "active_jobs": self._active,
                "rejected_jobs": self._rejected,
                "timeout_seconds": self.default_timeout_seconds,
                "mode": "cpu_only",
            }

    def run_bounded(self, fn, *args, **kwargs):
        if not self.acquire():
            return {"ok": False, "code": "RESOURCE_BUSY", "error": "Offline AI engine is busy; please retry shortly."}
        started = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            _elapsed = time.perf_counter() - started
            self.release()
