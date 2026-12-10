#!/usr/bin/env python3
"""Test bez Alexy: przepuszcza tekst przez Gemini i (opcjonalnie) zapisuje w Keep.

  python scripts/try_note.py "kup mleko jajka i chleb"            # tylko Gemini, bez zapisu
  python scripts/try_note.py --save "kup mleko jajka i chleb"     # Gemini + Google Keep

Konfiguracja jak w skillu: lambda/config.json albo zmienne środowiskowe.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from config import Config  # noqa: E402
from note_pipeline import NotePipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", help="tekst notatki, tak jak powiedziałbyś go Alexie")
    parser.add_argument("--save", action="store_true", help="zapisz naprawdę w Google Keep")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    config = Config.load()
    pipeline = NotePipeline(config)
    if args.save:
        missing = config.missing()
        if missing:
            sys.exit("Brak ustawień: " + ", ".join(missing))
        result = pipeline.create_note(args.text)
        print(f"Zapisano w Keep (id={result.keep_id}) w {result.seconds:.1f}s")
        note = result.note
    else:
        note = pipeline.structure(args.text)
    print(json.dumps(asdict(note), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
