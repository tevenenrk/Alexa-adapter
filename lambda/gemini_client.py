"""Zamiana surowej transkrypcji z Alexy na uporządkowaną notatkę przez Gemini."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import requests

log = logging.getLogger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM_PROMPT = """\
Jesteś asystentem, który zamienia dyktowane głosowo notatki na porządne notatki w Google Keep.

Dostajesz surowy tekst rozpoznany przez Alexę (rozpoznawanie mowy, więc bywają błędy,
brak interpunkcji, źle rozpoznane słowa lub nazwy). Twoje zadanie:
1. Popraw oczywiste błędy rozpoznawania mowy, interpunkcję i wielkie litery.
   NIE dopisuj informacji, których nie ma w tekście. Zachowaj liczby, daty, nazwy, godziny.
2. Wymyśl krótki tytuł (maksymalnie 6 słów).
3. Jeśli treść to lista rzeczy (zakupy, zadania do zrobienia, wyliczanka) -> type = "list"
   i rozbij ją na krótkie pozycje w "items". W przeciwnym razie type = "note" i treść w "text".
4. Język notatki: {language}.
5. Opcjonalnie zaproponuj 0-2 krótkie etykiety (np. "zakupy", "praca") w "labels".
Odpowiadasz wyłącznie JSON-em zgodnym ze schematem.
"""

RESPONSE_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "type": {"type": "STRING", "enum": ["note", "list"]},
        "text": {"type": "STRING"},
        "items": {"type": "ARRAY", "items": {"type": "STRING"}},
        "labels": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["title", "type"],
}


@dataclass
class StructuredNote:
    title: str
    text: str = ""
    items: List[str] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    is_list: bool = False
    used_gemini: bool = True

    @classmethod
    def fallback(cls, raw_text: str) -> "StructuredNote":
        """Notatka bez Gemini: tytuł = kilka pierwszych słów."""
        raw_text = raw_text.strip()
        words = raw_text.split()
        title = " ".join(words[:6]) + ("…" if len(words) > 6 else "")
        text = raw_text[:1].upper() + raw_text[1:]
        return cls(title=title[:1].upper() + title[1:], text=text, used_gemini=False)


class GeminiError(RuntimeError):
    pass


def _language_instruction(language: str) -> str:
    if not language or language.lower() in {"auto", "same", "taki sam"}:
        return "taki sam jak język dyktowanego tekstu"
    return f"{language} (jeśli tekst jest w innym języku, przetłumacz go)"


def parse_response(payload: Dict[str, Any]) -> StructuredNote:
    """Wyciąga notatkę z odpowiedzi generateContent."""
    try:
        parts = payload["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError) as exc:
        reason = payload.get("promptFeedback") or payload.get("candidates")
        raise GeminiError(f"Pusta odpowiedź Gemini: {reason!r}") from exc

    raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw[raw.find("{"):]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GeminiError(f"Gemini nie zwrócił poprawnego JSON-a: {raw[:200]!r}") from exc

    title = str(data.get("title") or "").strip()
    items = [str(i).strip() for i in data.get("items") or [] if str(i).strip()]
    text = str(data.get("text") or "").strip()
    is_list = data.get("type") == "list" and bool(items)
    if not is_list and not text and items:
        text = "\n".join(f"- {i}" for i in items)
    if not title:
        raise GeminiError("Gemini nie zwrócił tytułu")
    labels = [str(l).strip() for l in data.get("labels") or [] if str(l).strip()][:2]
    return StructuredNote(title=title, text=text, items=items if is_list else [],
                          labels=labels, is_list=is_list)


class GeminiClient:
    def __init__(self, api_key: str, model: str, timeout: float = 4.0,
                 thinking_budget: Optional[int] = 0, language: str = "polski",
                 session: Optional[requests.Session] = None) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.thinking_budget = thinking_budget
        self.language = language
        self.session = session or requests.Session()

    def _body(self, transcript: str, with_thinking_config: bool) -> Dict[str, Any]:
        gen_config: Dict[str, Any] = {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        }
        if with_thinking_config and self.thinking_budget is not None:
            gen_config["thinkingConfig"] = {"thinkingBudget": self.thinking_budget}
        return {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT.format(
                language=_language_instruction(self.language))}]},
            "contents": [{"role": "user", "parts": [{"text": transcript}]}],
            "generationConfig": gen_config,
        }

    def structure(self, transcript: str) -> StructuredNote:
        url = API_URL.format(model=self.model)
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

        resp = self.session.post(url, headers=headers, timeout=self.timeout,
                                 json=self._body(transcript, with_thinking_config=True))
        if resp.status_code == 400 and "thinking" in resp.text.lower():
            # Niektóre modele nie przyjmują thinkingBudget – ponów bez niego.
            log.info("Model %s odrzucił thinkingConfig, ponawiam bez niego", self.model)
            resp = self.session.post(url, headers=headers, timeout=self.timeout,
                                     json=self._body(transcript, with_thinking_config=False))
        if resp.status_code != 200:
            raise GeminiError(f"Gemini HTTP {resp.status_code}: {resp.text[:300]}")
        return parse_response(resp.json())
