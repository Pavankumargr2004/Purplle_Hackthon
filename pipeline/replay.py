from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import request


def _load_events(jsonl_path: Path) -> list[dict]:
    events = []
    with jsonl_path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                events.append(json.loads(line))
    return events


def _post_json(url: str, payload: dict) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=body, headers={"content-type": "application/json"}, method="POST")
    with request.urlopen(req, timeout=10) as response:
        text = response.read().decode("utf-8")
        return response.status, json.loads(text)


def simulate_realtime_stream(jsonl_path: str, target_url: str, batch_size: int = 10, speed: float = 1.0) -> None:
    events = _load_events(Path(jsonl_path))
    if not events:
        print(json.dumps({"status": "empty", "events": 0}))
        return

    print(json.dumps({"status": "streaming", "events": len(events), "api_url": target_url}))
    batch: list[dict] = []
    first_original = datetime.fromisoformat(events[0]["timestamp"].replace("Z", "+00:00"))
    last_original = None
    live_start = datetime.now(timezone.utc)

    for event in events:
        original = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
        if last_original is not None and speed > 0:
            delay = max(0.0, (original - last_original).total_seconds() / speed)
            time.sleep(min(delay, 2.0))
        last_original = original

        shifted = dict(event)
        shifted_time = live_start + (original - first_original)
        shifted["timestamp"] = shifted_time.isoformat().replace("+00:00", "Z")
        batch.append(shifted)
        if len(batch) >= batch_size:
            status_code, payload = _post_json(f"{target_url}/events/ingest", {"events": batch})
            print(json.dumps({"sent": len(batch), "status_code": status_code, "response": payload}))
            batch.clear()

    if batch:
        status_code, payload = _post_json(f"{target_url}/events/ingest", {"events": batch})
        print(json.dumps({"sent": len(batch), "status_code": status_code, "response": payload}))


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay JSONL events into the Store Intelligence API.")
    parser.add_argument("--events", required=True, help="JSONL event file produced by pipeline.detect")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--speed", type=float, default=30.0, help="Replay speed multiplier. Use 0 for no sleeping.")
    args = parser.parse_args()
    simulate_realtime_stream(args.events, args.api_url.rstrip("/"), args.batch_size, args.speed)


if __name__ == "__main__":
    main()
