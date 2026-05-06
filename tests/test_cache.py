import time
from agentic_qa.cache import TTLCache


def test_ttl_cache_set_get():
    c = TTLCache(ttl=60, max_items=10)
    c.set("k", {"v": 1})
    assert c.get("k") == {"v": 1}


def test_ttl_cache_expiry():
    c = TTLCache(ttl=0, max_items=10)
    c.set("k", "v")
    time.sleep(0.01)
    assert c.get("k") is None


def test_ttl_cache_eviction():
    c = TTLCache(ttl=60, max_items=2)
    c.set("a", 1); c.set("b", 2); c.set("c", 3)
    # one of the older keys must have been evicted
    present = [k for k in ("a", "b", "c") if c.get(k) is not None]
    assert len(present) == 2
