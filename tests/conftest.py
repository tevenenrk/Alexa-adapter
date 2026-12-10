import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lambda"))
# Testy nie mogą czytać prawdziwego lambda/config.json.
os.environ["ADAPTER_CONFIG_FILE"] = str(ROOT / "tests" / "nonexistent.json")
