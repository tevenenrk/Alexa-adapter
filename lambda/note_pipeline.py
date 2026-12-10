"""Tekst z Alexy -> Gemini -> Google Keep."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

from config import Config
from gemini_client import GeminiClient, StructuredNote
from keep_client import KeepWriter

log = logging.getLogger(__name__)


@dataclass
class NoteResult:
    note: StructuredNote
    keep_id: str
    seconds: float


class NotePipeline:
    def __init__(self, config: Config, gemini: Optional[GeminiClient] = None,
                 keep: Optional[KeepWriter] = None) -> None:
        self.config = config
        self.gemini = gemini
        if self.gemini is None and config.use_gemini and config.gemini_api_key:
            self.gemini = GeminiClient(
                api_key=config.gemini_api_key,
                model=config.gemini_model,
                timeout=config.gemini_timeout,
                thinking_budget=config.gemini_thinking_budget,
                language=config.note_language,
            )
        self.keep = keep or KeepWriter(
            email=config.google_email,
            master_token=config.google_master_token,
            device_id=config.keep_device_id,
            default_label=config.keep_label,
            state_file=config.keep_state_file,
        )

    def structure(self, transcript: str) -> StructuredNote:
        if self.gemini is None:
            return StructuredNote.fallback(transcript)
        try:
            return self.gemini.structure(transcript)
        except Exception:
            # Lepiej zapisać surowy tekst niż zgubić notatkę.
            log.exception("Gemini zawiódł – zapisuję surowy tekst")
            return StructuredNote.fallback(transcript)

    def create_note(self, transcript: str) -> NoteResult:
        start = time.monotonic()
        transcript = transcript.strip()
        if not transcript:
            raise ValueError("Pusta notatka")
        note = self.structure(transcript)
        t_gemini = time.monotonic() - start
        keep_id = self.keep.save(note)
        total = time.monotonic() - start
        log.info("Notatka %s zapisana (gemini=%.2fs, razem=%.2fs, gemini_użyty=%s)",
                 keep_id, t_gemini, total, note.used_gemini)
        return NoteResult(note=note, keep_id=keep_id, seconds=total)
