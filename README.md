# Hospital Bulk Processing System

A FastAPI-based bulk processing service that accepts CSV uploads of hospital records, validates them, creates hospitals via the [Hospital Directory API](https://hospital-directory.onrender.com/docs), and activates batches — all in a single request.

## Features

- **CSV Bulk Upload** — Upload a CSV with up to 20 hospitals; each row is created via the external API, then the entire batch is activated atomically.
- **CSV Validation** — Pre-validate your CSV format before processing.
- **Batch Status Tracking** — Poll batch status at any time.
- **Resume Failed Batches** — Re-process only the failed rows from a previous batch attempt.
- **Real-Time Progress** — WebSocket endpoint streams per-row progress updates.
- **Concurrent Processing** — Rows are processed concurrently with configurable concurrency limits.
- **Retry Logic** — Automatic retries with exponential backoff for transient API failures.
- **Render Deployment** — `render.yaml` Blueprint ready for one-click deploy.

## Project Structure

```
app/
  main.py              # FastAPI app entry point
  config.py            # Configuration via environment variables
  models.py            # Pydantic models
  csv_parser.py        # CSV parsing and validation
  hospital_client.py   # Async HTTP client for Hospital Directory API
  batch_store.py       # In-memory batch state store
  routes/
    bulk.py            # Bulk processing endpoints
    websocket.py       # WebSocket progress endpoint
  services/
    processor.py       # Core processing orchestration
tests/
  test_csv_parser.py   # CSV parser unit tests
  test_models.py       # Model validation tests
  test_processor.py    # Processor unit tests (mocked HTTP)
  test_routes.py       # Integration tests
render.yaml
requirements.txt
```

## Quick Start

### Prerequisites

- Python 3.8+

### Local Setup

```bash
# Clone the repository
git clone <repo-url>
cd hospital_system

# Create virtual environment
python3 -m venv hospital_system
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the server
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

## API Endpoints

### `POST /hospitals/bulk/`

Upload a CSV file to bulk-create hospitals.

**Request:** Multipart form data with a `file` field containing the CSV.

**CSV Format:**
```csv
name,address,phone
General Hospital,123 Main St,555-1234
City Clinic,456 Oak Ave,
```

- `name` — Required
- `address` — Required
- `phone` — Optional

**Example:**
```bash
curl -X POST http://localhost:8000/hospitals/bulk/ \
  -F "file=@hospitals.csv"
```

**Response:**
```json
{
  "batch_id": "550e8400-e29b-41d4-a716-446655440000",
  "total_hospitals": 2,
  "processed_hospitals": 2,
  "failed_hospitals": 0,
  "processing_time_seconds": 3.45,
  "batch_activated": true,
  "hospitals": [
    {
      "row": 1,
      "hospital_id": 101,
      "name": "General Hospital",
      "status": "created_and_activated"
    },
    {
      "row": 2,
      "hospital_id": 102,
      "name": "City Clinic",
      "status": "created_and_activated"
    }
  ]
}
```

### `POST /hospitals/bulk/validate`

Validate a CSV file without processing it.

```bash
curl -X POST http://localhost:8000/hospitals/bulk/validate \
  -F "file=@hospitals.csv"
```

### `GET /hospitals/bulk/{batch_id}/status`

Get the current processing status for a batch.

```bash
curl http://localhost:8000/hospitals/bulk/{batch_id}/status
```

### `POST /hospitals/bulk/{batch_id}/resume`

Resume processing for a batch that had failures. Only re-processes failed rows.

```bash
curl -X POST http://localhost:8000/hospitals/bulk/{batch_id}/resume
```

### `WebSocket /ws/{batch_id}`

Connect for real-time progress updates during batch processing.

```javascript
const ws = new WebSocket("ws://localhost:8000/ws/{batch_id}");
ws.onmessage = (event) => {
  const progress = JSON.parse(event.data);
  console.log(`Row ${progress.row}: ${progress.status} (${progress.progress_pct}%)`);
};
```

Progress messages:
```json
{
  "batch_id": "...",
  "row": 1,
  "name": "General Hospital",
  "status": "created",
  "hospital_id": 101,
  "progress_pct": 50.0,
  "processed": 1,
  "total": 2
}
```

### `GET /health`

Health check endpoint.

## Configuration

All settings can be configured via environment variables or a `.env` file:

| Variable | Default | Description |
|---|---|---|
| `HOSPITAL_API_BASE_URL` | `https://hospital-directory.onrender.com` | Base URL of the Hospital Directory API |
| `MAX_CSV_ROWS` | `20` | Maximum number of rows allowed in CSV |
| `MAX_CONCURRENT_REQUESTS` | `5` | Max concurrent requests to the external API |
| `REQUEST_TIMEOUT` | `30` | HTTP request timeout in seconds |

Copy `.env.example` to `.env` to get started:
```bash
cp .env.example .env
```

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage
python -m pytest tests/ -v --tb=short
```

## Processing Workflow

1. **Upload** — Client sends a CSV via `POST /hospitals/bulk/`
2. **Validate** — CSV is parsed and validated (headers, required fields, row limit)
3. **Batch ID** — A unique UUID is generated for the batch
4. **Create** — Each row is sent to `POST /hospitals/` on the external API concurrently (with semaphore-limited concurrency)
5. **Activate** — If all rows succeed, `PATCH /hospitals/batch/{batch_id}/activate` is called
6. **Result** — Comprehensive processing results are returned

If some rows fail, the batch is marked as `partially_failed` and can be resumed via the resume endpoint.

## Deployment on Render

1. Push to a Git repository (GitHub, GitLab, etc.)
2. On Render, create a **New Web Service**
3. Connect your repository
4. Render will auto-detect `render.yaml` or use these settings:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Deploy

## Architecture Decisions

- **FastAPI** — Async-native framework ideal for concurrent outbound HTTP calls, with built-in OpenAPI docs and WebSocket support.
- **httpx** — Async HTTP client with connection pooling for efficient communication with the external API.
- **In-Memory Store** — Dict-based batch state storage. Sufficient for the bounded workload (max 20 hospitals per batch).
- **Semaphore-Based Concurrency** — `asyncio.Semaphore` limits concurrent requests to prevent overwhelming the external API.
- **Retry with Backoff** — Up to 2 retries with exponential backoff for transient failures (502, 503, 504, 429).
