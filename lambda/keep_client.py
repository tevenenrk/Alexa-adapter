"""Zapisywanie notatek w Google Keep (nieoficjalna biblioteka gkeepapi).

Oficjalne Google Keep API działa tylko dla kont Google Workspace (firmowych),
dlatego dla zwykłego konta @gmail.com używamy gkeepapi + "master token".
"""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Optional

import gkeepapi

from gemini_client import StructuredNote

log = logging.getLogger(__name__)


class KeepWriter:
    """Trzyma zalogowaną sesję Keep między wywołaniami (ciepła Lambda / serwer)."""

    def __init__(self, email: str, master_token: str, device_id: str,
                 default_label: str = "", state_file: str = "") -> None:
        self.email = email
        self.master_token = master_token
        self.device_id = device_id
        self.default_label = default_label.strip()
        self.state_file = state_file
        self._keep: Optional[gkeepapi.Keep] = None
        self._lock = threading.Lock()

    # -- stan lokalny: przyspiesza synchronizację (nie trzeba pobierać wszystkich notatek)
    def _load_state(self) -> Optional[dict]:
        if not self.state_file or not os.path.isfile(self.state_file):
            return None
        try:
            with open(self.state_file, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:  # uszkodzony cache – po prostu pobierz od nowa
            log.warning("Nie udało się wczytać %s, pełna synchronizacja", self.state_file)
            return None

    def _save_state(self) -> None:
        if not self.state_file or self._keep is None:
            return
        try:
            tmp = self.state_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self._keep.dump(), fh)
            os.replace(tmp, self.state_file)
        except Exception:
            log.warning("Nie udało się zapisać stanu Keep", exc_info=True)

    def _client(self) -> gkeepapi.Keep:
        if self._keep is None:
            keep = gkeepapi.Keep()
            keep.authenticate(self.email, self.master_token, state=self._load_state(),
                              sync=False, device_id=self.device_id)
            self._keep = keep
        return self._keep

    def save(self, note: StructuredNote) -> str:
        """Tworzy notatkę i zwraca jej ID."""
        with self._lock:
            keep = self._client()
            labels = [l for l in [self.default_label, *note.labels] if l]
            if labels and keep._keep_version is None:  # noqa: SLF001
                # Etykiety są znane dopiero po synchronizacji – inaczej powstałyby duplikaty.
                keep.sync()

            if note.is_list:
                node = keep.createList(note.title, [(item, False) for item in note.items])
            else:
                node = keep.createNote(note.title, note.text)

            for name in labels:
                try:
                    node.labels.add(keep.findLabel(name, create=True))
                except Exception:
                    log.warning("Nie udało się dodać etykiety %r", name, exc_info=True)

            try:
                keep.sync()
            except Exception:
                # Sesja mogła wygasnąć – zaloguj się od nowa i spróbuj raz jeszcze.
                log.warning("Synchronizacja nieudana, ponawiam z nową sesją", exc_info=True)
                self._keep = None
                keep = self._client()
                keep.add(node)
                keep.sync()
            self._save_state()
            return node.id
