import copy
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, TypeVar

T = TypeVar("T")


class JsonFileStore:
    """Thread-safe atomic JSON key-value store backed by a single JSON file.

    File format: {"items": {"<id>": {...record...}}}
    """

    def __init__(self, file_path: Path):
        self.file_path = Path(file_path)
        self._lock = threading.RLock()
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            if not self.file_path.exists():
                self._write_items_unlocked({})

    def _read_items_unlocked(self) -> Dict[str, Dict[str, Any]]:
        if not self.file_path.exists():
            return {}
        try:
            raw = self.file_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        if not raw.strip():
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError(f"Corrupt JSON store root in {self.file_path}: expected object")
        items = data.get("items", {})
        if not isinstance(items, dict):
            raise ValueError(f"Corrupt JSON store 'items' in {self.file_path}: expected object")
        return items

    def _write_items_unlocked(self, items: Dict[str, Dict[str, Any]]) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"items": items}, indent=2, ensure_ascii=False)
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{self.file_path.name}.",
            suffix=".tmp",
            dir=str(self.file_path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            # Bounded retry for transient Windows file-indexer / antivirus locks
            last_err: Optional[Exception] = None
            for attempt in range(12):
                try:
                    os.replace(tmp_path, self.file_path)
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.005 * (attempt + 1))
            if last_err is not None:
                raise last_err
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def read_all(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._read_items_unlocked())

    def get(self, item_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            items = self._read_items_unlocked()
            item = items.get(item_id)
            return copy.deepcopy(item) if item is not None else None

    def upsert(self, item_id: str, dict_data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            items = self._read_items_unlocked()
            items[item_id] = copy.deepcopy(dict_data)
            self._write_items_unlocked(items)
            return copy.deepcopy(dict_data)

    def delete(self, item_id: str) -> bool:
        with self._lock:
            items = self._read_items_unlocked()
            if item_id not in items:
                return False
            del items[item_id]
            self._write_items_unlocked(items)
            return True

    def transaction(self, fn: Callable[[Dict[str, Dict[str, Any]]], T]) -> T:
        """Execute read-modify-write under the file lock and atomically persist."""
        with self._lock:
            items = self._read_items_unlocked()
            snapshot = copy.deepcopy(items)
            result = fn(items)
            if items != snapshot:
                self._write_items_unlocked(items)
            return result
