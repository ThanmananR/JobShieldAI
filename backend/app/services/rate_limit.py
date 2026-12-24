from collections import defaultdict, deque
from threading import Lock
from time import monotonic

_events: dict[int, deque[float]] = defaultdict(deque)
_lock = Lock()


def allow_investigation(user_id: int, maximum: int) -> bool:
    now = monotonic()
    with _lock:
        queue = _events[user_id]
        while queue and now - queue[0] >= 60:
            queue.popleft()
        if len(queue) >= maximum:
            return False
        queue.append(now)
        return True
