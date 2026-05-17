import json
import threading
from pathlib import Path
from typing import List

from config import Constants as cn

_PATH = Path(__file__).parent / cn.WATCHLIST_FILE
_lock = threading.Lock()


def load() -> List[str]:
    with _lock:
        if not _PATH.exists():
            return []
        try:
            data = json.loads(_PATH.read_text())
            if isinstance(data, list):
                return [str(t).upper().strip() for t in data if str(t).strip()]
        except Exception:
            return []
        return []


def save(tickers: List[str]) -> None:
    cleaned = sorted({t.upper().strip() for t in tickers if t and t.strip()})
    with _lock:
        _PATH.write_text(json.dumps(cleaned, indent=2))
