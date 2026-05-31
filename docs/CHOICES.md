# Choices

## 1. Detection Model Choice

Options considered: YOLOv8, YOLOv9, RT-DETR, MediaPipe, and a VLM-heavy approach. AI suggested YOLOv8 as the default because it is widely documented, easy to fine-tune, and integrates well with ByteTrack. I agree with that recommendation for the first production pass.

I would start with YOLOv8n or YOLOv8s for person detection because retail CCTV is latency-sensitive and the footage is 1080p at 15fps. A smaller model gives enough throughput to process multiple camera angles while leaving room for tracking and zone logic. If held-out clips show severe occlusion problems, I would evaluate RT-DETR because transformer detectors can be stronger in crowded scenes, but I would not start there without evidence because the deployment cost is higher.

For tracking, I would pair detections with ByteTrack. It is robust for low-confidence detections because it does not immediately discard weak boxes. That fits the challenge requirement to degrade gracefully during partial occlusion. For cross-camera deduplication and re-entry, I would add a lightweight signature made of appearance embedding, exit direction, time gap, and last zone. I would use a VLM only for offline calibration tasks such as checking whether a uniform color is staff-like in a specific store, not for every frame. Per-frame VLM inference is expensive and introduces avoidable latency.

## 2. Event Schema Rationale

Options considered: store raw detections only, store high-level metrics only, or store behavioural events. AI suggested keeping raw detections for auditability. I kept the spirit of that suggestion but chose behavioural events as the API boundary because the challenge scoring endpoints are expressed in behavioural terms: entry, exit, dwell, queue, abandonment, and re-entry.

The event schema preserves `confidence`, `is_staff`, and `metadata` so downstream analytics can stay honest about uncertainty. It also includes `session_seq`, which is small but useful: it lets us debug impossible sequences such as a `BILLING_QUEUE_JOIN` before an `ENTRY`. I did not expand the schema with bounding boxes because the required API does not need them and they would make the ingest surface heavier. In a full production deployment, I would store raw frame evidence separately in object storage and link to it from metadata.

The key design choice is to keep low-confidence events instead of suppressing them. Dropping low-confidence detections makes dashboards look stable while hiding camera problems. The heatmap and metrics endpoints therefore expose data confidence so store teams can tell whether a metric is operationally trustworthy.

## 3. API Architecture Choice

Options considered: FastAPI with SQLite, FastAPI with PostgreSQL and Redis, or a streaming-first stack with Kafka. AI suggested a queue-backed architecture as the most production-ready design. I chose FastAPI plus SQLite for this submission because the acceptance gate values a one-command local run and deterministic correctness. The storage code is isolated in `app/storage.py`, so the rest of the application does not depend on SQLite-specific behavior except SQL syntax that is easy to port.

The ingest endpoint is idempotent by `event_id` and returns partial success. That choice is more important than the database engine for this challenge. A real detection layer will occasionally resend a batch after a network timeout, and duplicate entries must not inflate visitor counts. Similarly, malformed events should be rejected record by record so one bad detection does not block hundreds of valid events.

For analytics, I compute metrics on read. That keeps the implementation easy to verify and avoids stale aggregates during scoring. At 40 stores in production, the first thing likely to break is repeated full scans for every dashboard poll. The migration path is clear: keep the same endpoints, add a background worker that maintains rolling aggregates, and use the raw events table as the source of truth for replays and audits.
