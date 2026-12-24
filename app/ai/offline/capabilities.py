"""Offline SpeechIntelligenceEngine, DocumentIntelligenceEngine,
WorkflowAutomationEngine, LocalModelRegistry, and ResourceManager.

Pure stdlib with strict honesty about installed vs optional models/libraries,
zero auto-downloads, CPU-only defaults, and bounded file/resource guards.
"""

from __future__ import annotations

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

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for m in self._models:
            counts[m.status] = counts.get(m.status, 0) + 1
        return {
            "total_registered": len(self._models),
            "counts": counts,
            "gpu_required": False,
            "auto_download_enabled": False,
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
        idempotency_key = hashlib.sha256(f"wf-v1|{wf}|{role}|{payload_hint[:200]}".encode("utf-8")).hexdigest()[:24]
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
        try:
            self._sem.release()
        except ValueError:
            pass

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
