"""A hand-written ordered index (no built-in dict/map).

Keys are kept in a sorted Python list, with the matching values in a
parallel list. Lookups use binary search, so GET is O(log n) and RANGE
queries are easy because the keys are already in lexicographic order.
"""


class SortedIndex:
    """Ordered key -> value index backed by two parallel sorted lists."""

    def __init__(self):
        self._keys = []
        self._values = []

    def _find(self, key):
        """Return the position where `key` is, or where it would be inserted."""
        lo, hi = 0, len(self._keys)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._keys[mid] < key:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def _has_at(self, pos, key):
        return pos < len(self._keys) and self._keys[pos] == key

    def get(self, key, default=None):
        """Return the value for `key`, or `default` if it is missing."""
        pos = self._find(key)
        if self._has_at(pos, key):
            return self._values[pos]
        return default

    def contains(self, key):
        return self._has_at(self._find(key), key)

    def put(self, key, value):
        """Insert or overwrite (last write wins). Return True if the key is new."""
        pos = self._find(key)
        if self._has_at(pos, key):
            self._values[pos] = value
            return False
        self._keys.insert(pos, key)
        self._values.insert(pos, value)
        return True

    def remove(self, key):
        """Delete `key`. Return True if it existed."""
        pos = self._find(key)
        if not self._has_at(pos, key):
            return False
        del self._keys[pos]
        del self._values[pos]
        return True

    def keys_between(self, start, end):
        """Keys in the inclusive range [start, end]; an empty bound means open."""
        pos = self._find(start) if start else 0
        result = []
        while pos < len(self._keys):
            key = self._keys[pos]
            if end and key > end:
                break
            result.append(key)
            pos += 1
        return result

    def items(self):
        """Yield (key, value) pairs in key order."""
        for i in range(len(self._keys)):
            yield self._keys[i], self._values[i]

    def keys(self):
        return list(self._keys)

    def clear(self):
        self._keys = []
        self._values = []

    def __len__(self):
        return len(self._keys)
