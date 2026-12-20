"""JSON persistence. Each update holds one lock until the file is replaced."""
from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path


class JsonFile:
    def __init__(self, path: Path, initial):
        self.path = path
        self.initial = initial
        self._lock = threading.Lock()

    def _read(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return self.initial()

    def read(self) -> dict:
        with self._lock:
            return self._read()

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False, indent=2)
        temp.replace(self.path)

    @contextmanager
    def edit(self):
        with self._lock:
            data = self._read()
            yield data
            self._write(data)
