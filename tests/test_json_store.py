import concurrent.futures
import json

from backend.storage.json_store import JsonFileStore


def test_concurrent_threaded_writes_integrity(tmp_path):
    store = JsonFileStore(tmp_path / "concurrent.json")
    thread_count = 20
    writes_per_thread = 10

    def worker(worker_id: int):
        for i in range(writes_per_thread):
            key = f"w{worker_id}_{i}"
            store.upsert(key, {"worker": worker_id, "seq": i})
            # Interleave transaction read-modify-write
            def _bump(items):
                counter = items.setdefault("_counter", {"value": 0})
                counter["value"] += 1

            store.transaction(_bump)

    with concurrent.futures.ThreadPoolExecutor(max_workers=thread_count) as pool:
        futures = [pool.submit(worker, wid) for wid in range(thread_count)]
        for f in futures:
            f.result()

    all_items = store.read_all()
    assert len(all_items) == thread_count * writes_per_thread + 1
    assert all_items["_counter"]["value"] == thread_count * writes_per_thread

    # Ensure raw JSON on disk is valid and parseable
    raw = json.loads((tmp_path / "concurrent.json").read_text(encoding="utf-8"))
    assert "items" in raw
    assert len(raw["items"]) == thread_count * writes_per_thread + 1
