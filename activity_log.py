import threading
from collections import deque
from datetime import datetime
from typing import Deque, Dict, List

from config import Constants as cn


class ActivityLog:
    """Thread-safe ring buffer of recent bot activity entries."""

    def __init__(self, maxlen: int = cn.ACTIVITY_LOG_MAX):
        self._entries: Deque[Dict] = deque(maxlen=maxlen)
        self._lock = threading.Lock()
        self._current_step: Dict[str, str] = {}  # bot_name -> current step text

    def log(self, bot: str, message: str, level: str = 'info') -> None:
        entry = {
            'time': datetime.now().strftime('%H:%M:%S'),
            'bot': bot,
            'message': message,
            'level': level,
        }
        with self._lock:
            self._entries.appendleft(entry)
            self._current_step[bot] = message

    def get_entries(self, limit: int = 50) -> List[Dict]:
        with self._lock:
            return list(self._entries)[:limit]

    def get_current_step(self, bot: str) -> str:
        with self._lock:
            return self._current_step.get(bot, 'idle')

    def get_all_current_steps(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._current_step)


# Module-level singleton — both bots and the dashboard share this instance.
activity_log = ActivityLog()
