"""Konfiguracja adaptera.

Wartości są czytane (w tej kolejności, wygrywa pierwsza znaleziona):
  1. zmienne środowiskowe (np. na własnym serwerze albo w AWS Lambda),
  2. plik ``config.json`` leżący obok tego pliku (wygodne w skillu
     "Alexa-hosted", który nie ma ustawień zmiennych środowiskowych).

Wzór pliku: ``config.example.json``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

CONFIG_FILE = Path(__file__).with_name("config.json")


def _load_file() -> Dict[str, Any]:
    path = Path(os.environ.get("ADAPTER_CONFIG_FILE", str(CONFIG_FILE)))
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path} musi zawierać obiekt JSON")
    return data


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "tak", "on"}


def _as_list(value: Any) -> List[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


@dataclass
class Config:
    # --- Gemini ---
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    gemini_timeout: float = 4.0
    # 0 = bez "myślenia" (najszybciej). Puste = domyślne ustawienie modelu.
    gemini_thinking_budget: Optional[int] = 0
    use_gemini: bool = True
    # Język, w którym ma powstać notatka. "auto" = taki jak dyktowany tekst.
    note_language: str = "polski"

    # --- Google Keep ---
    google_email: str = ""
    google_master_token: str = ""
    keep_device_id: str = "3c9a6b2f1d4e5a70"
    keep_label: str = ""  # np. "Alexa" – etykieta dodawana do każdej notatki
    keep_state_file: str = "/tmp/keep_state.json"

    # --- Alexa / bezpieczeństwo ---
    alexa_skill_id: str = ""
    allowed_user_ids: List[str] = field(default_factory=list)
    # True tylko na własnym serwerze (server.py): odpowiedz Alexie od razu,
    # a notatkę zrób w tle. W AWS Lambda / Alexa-hosted zostaw False.
    async_mode: bool = False

    @classmethod
    def load(cls) -> "Config":
        file_values = _load_file()

        def get(name: str, default: Any = None) -> Any:
            env = os.environ.get(name.upper())
            if env is not None:
                return env
            return file_values.get(name, file_values.get(name.upper(), default))

        thinking = get("gemini_thinking_budget", 0)
        return cls(
            gemini_api_key=str(get("gemini_api_key", "")),
            gemini_model=str(get("gemini_model", cls.gemini_model)),
            gemini_timeout=float(get("gemini_timeout", cls.gemini_timeout)),
            gemini_thinking_budget=None if thinking in (None, "") else int(thinking),
            use_gemini=_as_bool(get("use_gemini", True)),
            note_language=str(get("note_language", cls.note_language)),
            google_email=str(get("google_email", "")),
            google_master_token=str(get("google_master_token", "")),
            keep_device_id=str(get("keep_device_id", cls.keep_device_id)),
            keep_label=str(get("keep_label", "")),
            keep_state_file=str(get("keep_state_file", cls.keep_state_file)),
            alexa_skill_id=str(get("alexa_skill_id", "")),
            allowed_user_ids=_as_list(get("allowed_user_ids")),
            async_mode=_as_bool(get("async_mode", False)),
        )

    def missing(self) -> List[str]:
        """Lista brakujących, wymaganych ustawień."""
        out = []
        if not self.google_email:
            out.append("google_email")
        if not self.google_master_token:
            out.append("google_master_token")
        if self.use_gemini and not self.gemini_api_key:
            out.append("gemini_api_key")
        return out
