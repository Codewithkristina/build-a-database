"""Unit tests for the index, the store and persistence."""

import pytest

from kvstore.index import SortedIndex
from kvstore.store import KVStore, StoreError


class FakeClock:
    """Controllable clock so TTL tests don't need to sleep."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "data.db")


def test_index_sorted_and_last_write_wins():
    idx = SortedIndex()
    assert idx.put("b", "1") is True
    assert idx.put("a", "2") is True
    assert idx.put("b", "3") is False
    assert idx.keys() == ["a", "b"]
    assert idx.get("b") == "3"
    assert idx.remove("a") is True
    assert idx.remove("a") is False


def test_set_get_and_overwrite(db):
    s = KVStore(db)
    assert s.get("x") is None
    s.set("x", "1")
    s.set("x", "2")
    assert s.get("x") == "2"


def test_persistence_across_restart(db):
    s = KVStore(db)
    s.set("a", "1")
    s.set("a", "2")
    s.hset("h", "f", "v")
    s.push("l", "x", left=False)
    s.delete("gone")
    KVStore(db).set("gone", "y")
    KVStore(db).delete("gone")
    s2 = KVStore(db)
    assert s2.get("a") == "2"
    assert s2.hget("h", "f") == "v"
    assert s2.lrange("l", 0, -1) == ["x"]
    assert s2.exists("gone") is False


def test_torn_last_line_is_ignored(db):
    KVStore(db).set("k", "v")
    with open(db, "a", encoding="utf-8") as f:
        f.write('["SET", "bad"')  # simulated crash mid-write
    assert KVStore(db).get("k") == "v"


def test_delete_and_exists(db):
    s = KVStore(db)
    s.set("k", "v")
    assert s.exists("k")
    assert s.delete("k") is True
    assert s.delete("k") is False
    assert not s.exists("k")


def test_expire_and_ttl(db):
    clock = FakeClock()
    s = KVStore(db, clock=clock)
    assert s.ttl("k") == -2
    s.set("k", "v")
    assert s.ttl("k") == -1
    assert s.expire("k", 10) is True
    assert s.ttl("k") == 10
    clock.now += 11
    assert s.get("k") is None
    assert s.ttl("k") == -2
    assert s.expire("missing", 5) is False


def test_range_is_inclusive_and_sorted(db):
    s = KVStore(db)
    for key in ["c", "a", "b", "d"]:
        s.set(key, "1")
    assert s.range("b", "c") == ["b", "c"]
    assert s.range("", "") == ["a", "b", "c", "d"]


def test_incr_decr(db):
    s = KVStore(db)
    assert s.incr_by("n", 1) == 1
    assert s.incr_by("n", 1) == 2
    assert s.incr_by("n", -1) == 1
    s.set("word", "abc")
    with pytest.raises(StoreError):
        s.incr_by("word", 1)


def test_hashes(db):
    s = KVStore(db)
    assert s.hset("user", "name", "kim") is True
    assert s.hset("user", "name", "kris") is False
    s.hset("user", "age", "20")
    assert s.hget("user", "name") == "kris"
    assert s.hgetall("user") == [("age", "20"), ("name", "kris")]


def test_lists(db):
    s = KVStore(db)
    s.push("l", "b", left=False)
    s.push("l", "a", left=True)
    s.push("l", "c", left=False)
    assert s.lrange("l", 0, -1) == ["a", "b", "c"]
    assert s.lrange("l", 1, 1) == ["b"]
    assert s.lrange("l", 5, 9) == []


def test_wrong_type(db):
    s = KVStore(db)
    s.set("str", "v")
    with pytest.raises(StoreError):
        s.hset("str", "f", "v")
    with pytest.raises(StoreError):
        s.push("str", "v", left=True)


def test_transaction_commit_and_abort(db):
    s = KVStore(db)
    s.set("a", "1")
    s.begin()
    s.set("a", "2")
    s.set("b", "x")
    s.abort()
    assert s.get("a") == "1"
    assert s.get("b") is None

    s.begin()
    s.set("a", "3")
    s.commit()
    assert KVStore(db).get("a") == "3"


def test_uncommitted_transaction_not_on_disk(db):
    s = KVStore(db)
    s.begin()
    s.set("a", "1")
    assert KVStore(db).get("a") is None


def test_flushdb(db):
    s = KVStore(db)
    s.set("a", "1")
    s.flushdb()
    assert s.get("a") is None
    assert KVStore(db).get("a") is None
