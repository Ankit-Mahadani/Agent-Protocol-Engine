# Agent-Protocol-Engine

A simplified **Agent Discovery & Usage Platform** built with **Python + FastAPI** and **SQLite** persistence.  
The system registers AI agents, enables case-insensitive search, logs inter-agent usage with idempotency (enforced via DB `UNIQUE` constraint), aggregates usage statistics, and auto-generates tags via keyword extraction.

---

## Project Structure

```
Agent-Protocol-Engine/
├── main.py              # FastAPI application (all endpoints + models + SQLite setup)
├── requirements.txt     # Python dependencies
├── .gitignore           # Git ignore rules
├── agents.db            # SQLite database (auto-created on first run)
└── README.md            # Documentation + design answers
```

---

## Installation & Running

1. **Prerequisites:** Python 3.8+ installed.
2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Run the server:**
   ```bash
   uvicorn main:app --reload
   ```
4. **Interactive docs (Swagger UI):**  
   Open `http://127.0.0.1:8000/docs` in your browser.

---

## API Reference & Usage Examples

### Part 1 — Agent Registry

#### 1. Add Agent – `POST /agents`

```bash
curl -X POST http://127.0.0.1:8000/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "DocParser",
    "description": "Extracts structured data from PDFs",
    "endpoint": "https://api.example.com/parse"
  }'
```

**Response (201):**
```json
{
  "message": "Agent registered successfully",
  "agent": {
    "name": "DocParser",
    "description": "Extracts structured data from PDFs",
    "endpoint": "https://api.example.com/parse",
    "tags": ["extracts", "pdfs", "structured"]
  }
}
```

Tags are auto-generated from the description when not explicitly provided.

#### 2. List Agents – `GET /agents`

```bash
curl http://127.0.0.1:8000/agents
```

#### 3. Search Agents – `GET /search?q=pdf`

```bash
curl "http://127.0.0.1:8000/search?q=pdf"
```

Matches against name **OR** description **OR** tags (case-insensitive).

---

### Part 2 — Usage Logging

#### 4. Log Usage – `POST /usage`

```bash
curl -X POST http://127.0.0.1:8000/usage \
  -H "Content-Type: application/json" \
  -d '{
    "caller": "AgentA",
    "target": "DocParser",
    "units": 10,
    "request_id": "abc123"
  }'
```

- If the same `request_id` is sent again → **ignored** (DB `UNIQUE` constraint handles idempotency).
- If `target` or `caller` is not a registered agent → **404 error**.
- If `units` is ≤ 0 or fields are blank → **422 validation error**.

#### 5. Usage Summary – `GET /usage-summary`

```bash
curl http://127.0.0.1:8000/usage-summary
```

**Example response:**
```json
{
  "DocParser": 120,
  "Summarizer": 80
}
```

---

### Part 3 — Data Thinking (Edge Cases Handled)

| Scenario                          | Behaviour                                       |
| --------------------------------- | ------------------------------------------------ |
| Usage logged for unknown agent    | Returns **404** with descriptive error message   |
| Duplicate `request_id`            | Second request silently **ignored** (DB `UNIQUE` constraint) |
| Missing or blank required fields  | Returns **422** validation error (Pydantic)       |
| Duplicate agent name on register  | Returns **409** conflict error                    |
| `units` ≤ 0                       | Returns **422** — units must be positive          |

---

### Part 4 — Keyword Extraction (Option B – No LLM)

Tags are auto-generated from the agent description using simple keyword extraction:

1. Tokenise the description into lowercase words.
2. Filter out common stopwords and words shorter than 3 characters.
3. Return unique keywords, sorted alphabetically.

**Example:**  
`"Extracts structured data from PDFs"` → `["data", "extracts", "pdfs", "structured"]`

---

## Part 5 — Design Questions

### 1. How would you extend this system to support billing without double charging?

To avoid double charging I would layer the billing on top of the existing idempotency mechanism.  The `request_id` already has a `UNIQUE` constraint on the `usage_logs` table, so the database itself rejects duplicate inserts at the lowest level.  Rather than computing charges inside the HTTP request, I would publish a "usage recorded" event to a message queue (e.g. RabbitMQ or SQS) and let a separate Billing Service consume it.  That service wraps the charge calculation and a `processed_billing_keys` insert inside a single database transaction — if the key already exists, the event is safely skipped.  A quick Redis `SETNX` check before hitting the DB removes most retry noise.  This gives us exactly-once billing semantics even under network retries or message redelivery.

### 2. How would you store this data if scale increases (100K agents)?

Currently the system uses **SQLite**, which handles moderate scale well but would bottleneck at 100K+ agents.  I would migrate to **PostgreSQL** as the primary store with read replicas behind a load balancer.  Full-text search on descriptions would be offloaded to **Elasticsearch** or **Typesense** (synced via CDC), which handles fuzzy matching in milliseconds.  Hot agent lookups would sit in a **Redis** cache layer with invalidation on writes.  Usage logging, being write-heavy and append-only, fits a **time-series database** (ClickHouse / InfluxDB).  The `/usage-summary` endpoint would read from pre-aggregated **materialised views** updated by stream processors (e.g. Apache Flink), giving sub-millisecond response times instead of scanning millions of rows on every request.

---

## Reflection on AI Usage

> **a.** Yes, I used an AI coding assistant (Gemini / ChatGPT) during this assignment.  
> **b.** I used it primarily for brainstorming the design-question answers (Part 5) and for double-checking Pydantic v2 validator syntax. All code logic, architecture decisions, and endpoint structure were written by me; AI suggestions were adapted and rewritten to fit the project context.  
> **c.** I chose not to rely on AI for the core API logic (idempotency handling, search, keyword extraction) because those are fundamental concepts I wanted to demonstrate understanding of through my own implementation.
