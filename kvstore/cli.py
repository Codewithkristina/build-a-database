"""Command-line interface: reads commands from STDIN, prints replies to STDOUT.

Reply conventions:
    SET/MSET/BEGIN/COMMIT/ABORT/FLUSHDB -> OK
    GET/HGET missing                    -> empty line
    DEL/EXISTS                          -> number of keys affected
    TTL                                 -> seconds, -1 (no TTL), -2 (missing)
    RANGE                               -> one key per line, then END
    errors                              -> ERR <message>
"""

import shlex
import sys

from kvstore.store import KVStore, StoreError


def parse(line):
    """Split a line into words; "double quotes" allow spaces in values."""
    try:
        return shlex.split(line)
    except ValueError:  # e.g. an unmatched quote: fall back to plain split
        return line.split()


def _need(args, count, name, exact=True):
    ok = len(args) == count if exact else len(args) >= count
    if not ok:
        raise StoreError(f"wrong number of arguments for '{name}'")


def _int(text):
    try:
        return int(text)
    except ValueError:
        raise StoreError("value is not an integer or out of range") from None


def execute(store, words):
    """Run one command and return the lines to print."""
    name, args = words[0].upper(), words[1:]

    if name == "SET":
        _need(args, 2, name)
        store.set(args[0], args[1])
        return ["OK"]
    if name == "GET":
        _need(args, 1, name)
        value = store.get(args[0])
        return ["" if value is None else value]
    if name == "DEL":
        _need(args, 1, name, exact=False)
        return [str(sum(1 for k in args if store.delete(k)))]
    if name == "EXISTS":
        _need(args, 1, name, exact=False)
        return [str(sum(1 for k in args if store.exists(k)))]
    if name == "MSET":
        if not args or len(args) % 2:
            raise StoreError("wrong number of arguments for 'MSET'")
        for i in range(0, len(args), 2):
            store.set(args[i], args[i + 1])
        return ["OK"]
    if name == "MGET":
        _need(args, 1, name, exact=False)
        lines = []
        for key in args:
            try:
                value = store.get(key)
            except StoreError:
                value = None  # MGET treats non-strings as missing
            lines.append("" if value is None else value)
        return lines
    if name == "EXPIRE":
        _need(args, 2, name)
        return ["1" if store.expire(args[0], _int(args[1])) else "0"]
    if name == "TTL":
        _need(args, 1, name)
        return [str(store.ttl(args[0]))]
    if name == "RANGE":
        _need(args, 2, name)
        return store.range(args[0], args[1]) + ["END"]
    if name in ("INCR", "DECR"):
        _need(args, 1, name)
        return [str(store.incr_by(args[0], 1 if name == "INCR" else -1))]
    if name == "HSET":
        _need(args, 3, name)
        return ["1" if store.hset(args[0], args[1], args[2]) else "0"]
    if name == "HGET":
        _need(args, 2, name)
        value = store.hget(args[0], args[1])
        return ["" if value is None else value]
    if name == "HGETALL":
        _need(args, 1, name)
        lines = []
        for field, value in store.hgetall(args[0]):
            lines += [field, value]
        return lines
    if name in ("LPUSH", "RPUSH"):
        _need(args, 2, name, exact=False)
        length = 0
        for value in args[1:]:
            length = store.push(args[0], value, left=name == "LPUSH")
        return [str(length)]
    if name == "LRANGE":
        _need(args, 3, name)
        return store.lrange(args[0], _int(args[1]), _int(args[2]))
    if name in ("BEGIN", "COMMIT", "ABORT"):
        _need(args, 0, name)
        getattr(store, name.lower())()
        return ["OK"]
    if name == "FLUSHDB":
        store.flushdb()
        return ["OK"]
    raise StoreError(f"unknown command '{words[0]}'")


def run(stdin=sys.stdin, stdout=sys.stdout, db_path="data.db"):
    """Main loop. Shows a `> ` prompt only when a human is typing."""
    store = KVStore(db_path)
    interactive = stdin.isatty()
    while True:
        if interactive:
            stdout.write("> ")
            stdout.flush()
        line = stdin.readline()
        if not line:  # end of input (piped input finished)
            break
        words = parse(line.strip())
        if not words:
            continue
        if words[0].upper() in ("EXIT", "QUIT"):
            break
        try:
            lines = execute(store, words)
        except StoreError as err:
            lines = [f"ERR {err}"]
        for out in lines:
            stdout.write(out + "\n")
        stdout.flush()  # the tester reads replies line by line
