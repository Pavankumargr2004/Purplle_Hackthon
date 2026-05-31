# Apex Store Intelligence

End-to-end Store Intelligence API for the Purplle/Apex retail CCTV challenge. It turns CCTV-derived visitor events into live offline conversion metrics, funnel drop-offs, heatmaps, operational anomalies, and a local live dashboard.

## Five-command setup

```bash
git clone <your-private-repo-url>
cd Purplle
docker compose up --build
python -m pipeline.detect --output sample_data/generated_events.jsonl --start-time 2099-01-01T10:00:00Z
python -m pipeline.replay --events sample_data/generated_events.jsonl --api-url http://localhost:8000 --speed 30
```

Open the dashboard at `http://localhost:8000`.

## What ships

- `app/`: FastAPI service with idempotent event ingest, SQLite persistence, metrics, funnel, heatmap, anomaly, and health endpoints.
- `pipeline/`: CCTV-to-event contract. It includes a deterministic fallback stream and a documented adapter point for YOLO/RT-DETR + ByteTrack.
- `dashboard/`: Dependency-free live web UI polling the API every 1.5 seconds.
- `tests/`: Edge-case tests with prompt blocks at the top of each file, as required by the brief.
- `docs/DESIGN.md` and `docs/CHOICES.md`: Architecture and trade-off documentation.

## API quick checks

```bash
curl http://localhost:8000/health
curl http://localhost:8000/stores/STORE_BLR_002/metrics
curl http://localhost:8000/stores/STORE_BLR_002/funnel
curl http://localhost:8000/stores/STORE_BLR_002/heatmap
curl http://localhost:8000/stores/STORE_BLR_002/anomalies
```

## Run against challenge clips

Place the challenge ZIP contents outside Git, for example:

```text
data/challenge/
  clips/
  store_layout.json
  pos_transactions.csv
```

Then run:

```bash
python -m pipeline.detect --input data/challenge/clips --layout data/challenge/store_layout.json --store-id STORE_BLR_002 --output data/events.jsonl
python -m pipeline.replay --events data/events.jsonl --api-url http://localhost:8000 --speed 20
```

For POS correlation, either load a file already in challenge schema:

```bash
curl -X POST http://localhost:8000/pos/load -H "content-type: application/json" -d "{\"path\":\"data/challenge/pos_transactions.csv\"}"
```

Or convert the raw Brigade sales export first:

```bash
python -m pipeline.pos_bridge --input "data/challenge/Brigade_Bangalore.csv" --output data/challenge/pos_transactions.csv
```

## Event schema

`POST /events/ingest` accepts up to 500 events per batch. It validates each event independently, deduplicates by `event_id`, and returns partial success:

```json
{
  "accepted": 498,
  "duplicate": 1,
  "rejected": 1,
  "errors": [{"index": 17, "event_id": "...", "error": "zone_id is required for zone events"}]
}
```

## Novelty worth calling out

The project is not just a CRUD API over events. It adds an evidence-aware analytics layer:

- The dashboard is an "evidence cockpit": every KPI is paired with session count, confidence, and anomaly evidence.
- `data_quality` travels with metrics and heatmaps so low-confidence or low-sample answers are visible.
- Conversion is session-based and time-correlated to billing-zone presence, avoiding the common mistake of dividing POS rows by raw entries.
- Anomalies include suggested actions, making the API useful to store operations teams rather than only analysts.
- The pipeline keeps low-confidence detections instead of suppressing them, which preserves uncertainty for downstream decisions.

## Tests

Inside Docker:

```bash
docker compose run --rm api coverage run -m pytest
docker compose run --rm api coverage report --fail-under=70
```

Locally:

```bash
python -m pip install -r requirements.txt
pytest
```

## Production notes

SQLite is intentional for a take-home: it keeps `docker compose up` simple and reliable. The service boundary is still clean enough to replace `app/storage.py` with PostgreSQL when event volume or concurrent writes require it.
