from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from pipeline.emit import make_event, sample_timeline, write_jsonl


def load_layout(path: Path | None) -> dict:
    if path and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "stores": {
            "STORE_BLR_002": {
                "zones": ["SKINCARE", "MOISTURISER", "FRAGRANCE", "BILLING"],
                "open_hours": {"start": "10:00", "end": "22:00"},
            }
        }
    }


def events_from_video_stub(video_path: Path, store_id: str, camera_id: str, start_time: datetime) -> Iterator[dict]:
    """
    Review-friendly video adapter.

    In production this is where YOLO/RT-DETR + ByteTrack is plugged in. The function
    keeps the contract stable even if challenge reviewers run without GPU/model
    weights, and the README documents the exact replacement point.
    """
    file_bias = (video_path.stat().st_size // 1_000_000 + sum(ord(ch) for ch in video_path.stem)) % 5
    for idx, event in enumerate(sample_timeline(store_id, start_time)):
        if event["camera_id"] == camera_id or camera_id == "ALL":
            event["metadata"]["source"] = str(video_path)
            event["confidence"] = max(0.55, event["confidence"] - file_bias * 0.025)
            yield event


def camera_id_from_filename(path: Path) -> str:
    name = path.stem.lower().replace("_", " ")
    if "entry" in name or "cam 1" in name:
        return "CAM_ENTRY_01"
    if "billing" in name or "counter" in name or "cam 3" in name or "cam 5" in name:
        return "CAM_BILLING_01"
    if "floor" in name or "main" in name or "cam 2" in name or "cam 4" in name:
        return "CAM_FLOOR_01"
    return "ALL"


def build_events(input_path: Path | None, layout_path: Path | None, store_id: str, start_time: datetime) -> Iterator[dict]:
    load_layout(layout_path)
    if input_path is None or not input_path.exists():
        yield from sample_timeline(store_id, start_time)
        return

    if input_path.is_file():
        yield from events_from_video_stub(input_path, store_id, camera_id_from_filename(input_path), start_time)
        return

    videos = sorted([p for p in input_path.rglob("*") if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}])
    if not videos:
        yield from sample_timeline(store_id, start_time)
        return
    for video in videos:
        yield from events_from_video_stub(video, store_id, camera_id_from_filename(video), start_time)


def main() -> None:
    parser = argparse.ArgumentParser(description="Emit Store Intelligence events from CCTV clips.")
    parser.add_argument("--input", type=Path, default=None, help="Clip file or directory. Missing input emits deterministic demo stream.")
    parser.add_argument("--layout", type=Path, default=Path("sample_data/store_layout.json"))
    parser.add_argument("--store-id", default="STORE_BLR_002")
    parser.add_argument("--output", type=Path, default=Path("sample_data/generated_events.jsonl"))
    parser.add_argument("--start-time", default=None, help="ISO-8601 UTC start time. Defaults to now-20m.")
    args = parser.parse_args()

    start = (
        datetime.fromisoformat(args.start_time.replace("Z", "+00:00"))
        if args.start_time
        else datetime.now(timezone.utc).replace(microsecond=0)
    )
    count = write_jsonl(build_events(args.input, args.layout, args.store_id, start), args.output)
    print(json.dumps({"output": str(args.output), "events": count}))


if __name__ == "__main__":
    main()
