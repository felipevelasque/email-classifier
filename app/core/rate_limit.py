"""Limite de requisições por IP, em memória.

Cada análise pode chamar a OpenAI, que é paga. Este limite impede que um
mesmo cliente dispare muitas análises seguidas. Ele vale por processo: com
vários workers ou instâncias, cada um conta separado.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.settings import RATE_LIMIT_PER_MINUTE

WINDOW_SECONDS = 60


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: float = WINDOW_SECONDS) -> None:
        self.max_requests = max_requests
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> float:
        """Registra uma requisição. Retorna 0 se permitida, ou os segundos até liberar."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.max_requests:
                return self.window - (now - hits[0])
            hits.append(now)
            return 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter(RATE_LIMIT_PER_MINUTE)


def rate_limit(request: Request) -> None:
    """Dependência do FastAPI: responde 429 quando o IP passa do limite."""
    if limiter.max_requests <= 0:  # 0 desliga o limite
        return
    ip = request.client.host if request.client else "desconhecido"
    wait = limiter.check(ip)
    if wait > 0:
        raise HTTPException(
            429,
            detail="Muitas análises seguidas. Tente de novo em instantes.",
            headers={"Retry-After": str(math.ceil(wait))},
        )
