"""Small utilities: haversine distance + tiny TTL cache used by the search API."""
import math
import time

from app.config import CACHE_SECONDS


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance between two points on Earth in km (standard haversine formula)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


class TTLCache:
    """Very small in-memory cache with a time-to-live (keeps search fast)."""

    def __init__(self, ttl: int = CACHE_SECONDS):
        self.ttl = ttl
        self.store: dict = {}

    def get(self, key):
        hit = self.store.get(key)
        if not hit:
            return None
        value, stamp = hit
        if time.time() - stamp > self.ttl:
            del self.store[key]
            return None
        return value

    def set(self, key, value):
        self.store[key] = (value, time.time())


cache = TTLCache()
