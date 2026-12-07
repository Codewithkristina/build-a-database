"""The key-value store: in-memory index + append-only persistence.

Design:
  * Every change is described as a "record" (a small list such as
    ["SET", key, value]). `_write` logs the record to disk and then
    `_apply` changes memory. Startup replay calls `_apply` on each
    record from the file, so memory is always rebuilt the same way.
  * Values are a str, a SortedIndex (hash) or a list (list type).
  * Expiry times are absolute Unix timestamps kept in a second index.
    Expired keys are removed lazily, the next time they are touched.
  * Transactions buffer their records; COMMIT writes them as one block,
    ABORT throws them away and rebuilds memory from the file.
"""

import math
import time

from kvstore.index import SortedIndex
from kvstore.storage import AppendOnlyLog


class StoreError(Exception):
    """A user-facing error (printed as `ERR <message>`)."""


WRONG_TYPE = "WRONGTYPE operation against a key holding the wrong kind of value"


class KVStore:
    def __init__(self, path="data.db", clock=time.time):
        self._log = AppendOnlyLog(path)
        self._clock = clock
        self._data = SortedIndex()
        self._expiry = SortedIndex()
        self._tx_buffer = None  # None = no transaction open
        self._replay()

    # ---------- persistence ----------

    def _replay(self):
        """Rebuild the in-memory index from data.db."""
        self._data.clear()
        self._expiry.clear()
        for record in self._log.read_records():
            self._apply(record)

    def _write(self, record):
        """Persist a record (or buffer it inside a transaction), then apply it."""
        if self._tx_buffer is not None:
            self._tx_buffer.append(record)
        else:
            self._log.append([record])
        self._apply(record)

    def _apply(self, record):
        """Change memory according to one record. Used by writes and replay."""
        op = record[0]
        if op == "SET":
            self._data.put(record[1], record[2])
            self._expiry.remove(record[1])  # a new SET clears any TTL
        elif op == "DEL":
            self._data.remove(record[1])
            self._expiry.remove(record[1])
        elif op == "EXPIREAT":
            self._expiry.put(record[1], float(record[2]))
        elif op == "HSET":
            table = self._data.get(record[1])
            if not isinstance(table, SortedIndex):
                table = SortedIndex()
                self._data.put(record[1], table)
            table.put(record[2], record[3])
        elif op in ("LPUSH", "RPUSH"):
            items = self._data.get(record[1])
            if not isinstance(items, list):
                items = []
                self._data.put(record[1], items)
            if op == "LPUSH":
                items.insert(0, record[2])
            else:
                items.append(record[2])
        elif op == "FLUSHDB":
            self._data.clear()
            self._expiry.clear()

    # ---------- helpers ----------

    def _lookup(self, key):
        """Return the live value for `key`, or None if missing/expired."""
        deadline = self._expiry.get(key)
        if deadline is not None and self._clock() >= deadline:
            self._data.remove(key)
            self._expiry.remove(key)
            return None
        return self._data.get(key)

    def _typed(self, key, kind):
        """Return the value if it is `kind` (or None if missing); else raise."""
        value = self._lookup(key)
        if value is not None and not isinstance(value, kind):
            raise StoreError(WRONG_TYPE)
        return value

    # ---------- strings ----------

    def set(self, key, value):
        self._write(["SET", key, value])

    def get(self, key):
        return self._typed(key, str)

    def delete(self, key):
        if self._lookup(key) is None:
            return False
        self._write(["DEL", key])
        return True

    def exists(self, key):
        return self._lookup(key) is not None

    def incr_by(self, key, amount):
        current = self._typed(key, str)
        try:
            number = int(current) if current is not None else 0
        except ValueError:
            raise StoreError("value is not an integer or out of range") from None
        number += amount
        deadline = self._expiry.get(key)
        self._write(["SET", key, str(number)])
        if deadline is not None:  # INCR keeps an existing TTL
            self._write(["EXPIREAT", key, deadline])
        return number

    # ---------- expiration ----------

    def expire(self, key, seconds):
        if self._lookup(key) is None:
            return False
        self._write(["EXPIREAT", key, self._clock() + seconds])
        return True

    def ttl(self, key):
        """Seconds left; -1 if the key has no TTL; -2 if it does not exist."""
        if self._lookup(key) is None:
            return -2
        deadline = self._expiry.get(key)
        if deadline is None:
            return -1
        return max(0, math.ceil(deadline - self._clock()))

    # ---------- range ----------

    def range(self, start, end):
        return [k for k in self._data.keys_between(start, end) if self._lookup(k) is not None]

    # ---------- hashes ----------

    def hset(self, name, field, value):
        table = self._typed(name, SortedIndex)
        is_new = table is None or not table.contains(field)
        self._write(["HSET", name, field, value])
        return is_new

    def hget(self, name, field):
        table = self._typed(name, SortedIndex)
        return None if table is None else table.get(field)

    def hgetall(self, name):
        table = self._typed(name, SortedIndex)
        return [] if table is None else list(table.items())

    # ---------- lists ----------

    def push(self, key, value, left):
        self._typed(key, list)
        self._write(["LPUSH" if left else "RPUSH", key, value])
        return len(self._data.get(key))

    def lrange(self, key, start, stop):
        items = self._typed(key, list) or []
        size = len(items)
        if start < 0:
            start = max(0, size + start)
        if stop < 0:
            stop = size + stop
        stop = min(stop, size - 1)
        if start > stop:
            return []
        return items[start : stop + 1]

    # ---------- transactions ----------

    def begin(self):
        if self._tx_buffer is not None:
            raise StoreError("transaction already in progress")
        self._tx_buffer = []

    def commit(self):
        if self._tx_buffer is None:
            raise StoreError("no transaction in progress")
        self._log.append(self._tx_buffer)
        self._tx_buffer = None

    def abort(self):
        if self._tx_buffer is None:
            raise StoreError("no transaction in progress")
        self._tx_buffer = None
        self._replay()  # memory goes back to what is on disk

    # ---------- management ----------

    def flushdb(self):
        self._write(["FLUSHDB"])
