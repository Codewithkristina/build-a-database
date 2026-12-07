# Build a Database: Simple Key-Value Store

CSCE 4350 project — Kristina Ghimire (EUID: kg0898)

A persistent key-value store in Python. Commands come in on STDIN, replies go to STDOUT.
Every write is appended to `data.db` and flushed to disk; on startup the log is replayed
to rebuild the in-memory index.

## Run

```
python main.py
```

Piped (how Gradebot uses it):

```
printf 'SET a 1\nGET a\nEXIT\n' | python main.py
```

## Commands

| Command | Reply |
| --- | --- |
| `SET key value` | `OK` |
| `GET key` | value, or an empty line if missing |
| `DEL key [key ...]` | number of keys deleted |
| `EXISTS key [key ...]` | number of keys that exist |
| `MSET k1 v1 [k2 v2 ...]` | `OK` |
| `MGET k1 [k2 ...]` | one line per key (empty if missing) |
| `EXPIRE key seconds` | `1` if set, `0` if key missing |
| `TTL key` | seconds left, `-1` no TTL, `-2` missing |
| `RANGE start end` | keys in `[start, end]` in order, then `END` (`""` = open bound) |
| `BEGIN` / `COMMIT` / `ABORT` | `OK` |
| `HSET hash field value` | `1` if new field, `0` if updated |
| `HGET hash field` | value or empty line |
| `HGETALL hash` | field and value on alternating lines |
| `LPUSH` / `RPUSH key value [...]` | new list length |
| `LRANGE key start stop` | elements, one per line (negative indexes allowed) |
| `INCR key` / `DECR key` | new value |
| `FLUSHDB` | `OK` |
| `EXIT` | quits |

Errors print as `ERR <message>`. Values with spaces can be quoted: `SET msg "hello world"`.

## Design

- **`kvstore/index.py`** — `SortedIndex`: my own index (no `dict`). Keys live in a sorted
  list searched with hand-written binary search, so lookups are O(log n) and range
  queries are a simple scan. Writing an existing key overwrites it (last write wins).
- **`kvstore/storage.py`** — `AppendOnlyLog`: one JSON record per line in `data.db`,
  appended and `fsync`ed. A half-written last line (crash) is skipped on replay.
- **`kvstore/store.py`** — `KVStore`: every change becomes a record that is logged then
  applied; startup replays the same records. TTLs are stored as absolute timestamps and
  expire lazily. Transactions buffer records until `COMMIT`; `ABORT` discards them and
  rebuilds memory from disk.
- **`kvstore/cli.py`** — parses commands and formats replies.

## Tests and lint

```
pip install pytest ruff
pytest -v
ruff check . && ruff format --check .
```

GitHub Actions runs both on every push (`.github/workflows/ci.yml`).

## Gradebot

```
gradebot project1 --dir . --run "python main.py"
```

Result: `gradebot_screenshot.png`.
