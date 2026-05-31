# Design

## Overview

Apex Store Intelligence is built as a pipeline with a stable event contract in the middle. The detection side is allowed to change as better models become available, but the API side consumes the same structured events every time. That separation is important for this challenge because the scoring harness can test the API using held-out event data even when the local machine does not have GPU support for CCTV inference.

The system has four stages:

1. `pipeline.detect` processes clips and emits JSONL behavioural events.
2. `pipeline.replay` sends those events to `POST /events/ingest`, either in batches or as simulated real time.
3. `app/` stores validated events in SQLite and computes session-aware metrics on request.
4. `dashboard/index.html` polls the API and shows live visitors, conversion, queue depth, heatmap scores, and anomalies without any CDN dependency.

The event schema follows the challenge fields closely. The API stores every event with its confidence and metadata. Low-confidence detections are not dropped because suppressing them would make downstream counts look cleaner than they are. Instead, API responses expose `data_quality.avg_confidence`, `low_sample`, and zone-level `data_confidence` flags.

## Detection Flow

The submitted pipeline includes a deterministic fallback stream so reviewers can run the project without model weights or challenge videos. When pointed at the challenge clips, `pipeline.detect` maps camera filenames to entry, floor, and billing roles, folds basic file evidence into confidence, and emits a schema-valid JSONL stream. The intended production adapter point is `events_from_video_stub` in `pipeline/detect.py`. That function is where YOLOv8/RT-DETR detections and ByteTrack identities plug in. The rest of the pipeline does not care whether detections came from a GPU model, a CPU model, or a replayed fixture as long as it receives visitor tracks, timestamps, zones, and confidence.

For a real deployment, the detection layer would run person detection every N frames, use ByteTrack for within-camera continuity, and use a lightweight appearance plus trajectory signature for cross-camera deduplication. Entry direction is derived from crossing an entry threshold line in the store layout. Zone events are generated from track centroids entering named polygons. Billing queue depth is computed from active non-staff tracks in the billing polygon.

## Intelligence API

The API uses FastAPI and SQLite. `POST /events/ingest` accepts up to 500 events, validates each one independently, deduplicates by `event_id`, and returns partial success. A malformed event therefore does not poison a whole batch. This matters because real detection systems produce occasional bad records during occlusion, camera shake, and model upgrades.

Metrics are computed from current events, not stale snapshots. Unique visitors are based on visitor session IDs for `ENTRY` and `REENTRY`; staff events are excluded before metric computation. Conversion is correlated by store and time: a visitor with billing-zone presence within five minutes before a POS transaction is counted as converted. Funnel counts use sessions, not raw event counts, so re-entry does not inflate the entry stage.

The anomaly layer is intentionally practical. It detects billing queue spikes, conversion drops against the current data baseline, and dead zones with no visits in the recent window. Each anomaly includes severity, observed value, expected value, and a suggested action, because a store operator needs to know what to do next.

## AI-Assisted Decisions

An LLM shaped the event contract by pushing for explicit confidence propagation instead of only accepting high-confidence detections. I agreed with that suggestion because confidence calibration is named in the scoring rubric and because retail operators need to distinguish "quiet store" from "weak camera evidence."

For storage, AI suggested PostgreSQL plus a message queue as the more scalable production design. I overrode that for the take-home and chose SQLite behind a small storage module. The challenge acceptance gate rewards a clean `docker compose up` and endpoint correctness; PostgreSQL can be swapped in later without changing the API contract.

For the dashboard, AI suggested a terminal dashboard because it is quicker. I chose a web UI instead. The bonus points ask for proof that the pipeline and API are connected, and a browser view with queue, conversion, heatmap, and anomalies makes the system feel closer to an operator tool.

## Failure Modes

The biggest detection risk is identity confusion during re-entry: a customer leaving and another entering from the same direction can look similar if the model only uses trajectory. The mitigation is to combine trajectory, appearance embeddings, and a short re-entry cooldown instead of relying on one signal.

The biggest API risk is computing too much on every request once the system reaches 40 stores. The current implementation is correct and simple for the challenge. At production volume, I would add append-only event storage, materialized rolling aggregates, and a worker that updates store metrics incrementally.
