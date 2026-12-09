"""Append-only, hash-chained audit log: editing or removing an earlier line is detectable."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def log_path() -> Path:
    return Path(os.getenv("AUDIT_LOG", "audit_log.jsonl"))


def _digest(entry: dict) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()


def read() -> list[dict]:
    path = log_path()
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def record(report_id: str, event: str, details: dict) -> None:
    entries = read()
    entry = {"time": datetime.now(timezone.utc).isoformat(), "report_id": report_id, "event": event,
             "details": details, "previous_hash": entries[-1]["hash"] if entries else ""}
    entry["hash"] = _digest(entry)
    with open(log_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def verify() -> bool:
    previous = ""
    for entry in read():
        body = {k: v for k, v in entry.items() if k != "hash"}
        if body["previous_hash"] != previous or _digest(body) != entry["hash"]:
            return False
        previous = entry["hash"]
    return True
