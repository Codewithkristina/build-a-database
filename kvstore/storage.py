"""Append-only log file (data.db).

Every change is written as one JSON array per line, for example:
    ["SET", "name", "Kristina"]
    ["EXPIREAT", "session", 1765080000.0]
The file is only ever appended to, never rewritten. On startup the
store replays these records in order to rebuild its in-memory index.
"""

import json
import os


class AppendOnlyLog:
    """Reads and appends change records to a single log file."""

    def __init__(self, path):
        self.path = path

    def read_records(self):
        """Yield every valid record in the log, oldest first.

        A line that is not valid JSON (e.g. half-written during a crash)
        is skipped, so a torn last write never breaks recovery.
        """
        if not os.path.exists(self.path):
            return
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, list) and record:
                    yield record

    def append(self, records):
        """Append records and force them to disk before returning."""
        if not records:
            return
        with open(self.path, "a", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record) + "\n")
            f.flush()
            os.fsync(f.fileno())
