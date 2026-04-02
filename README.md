# Agent-Protocol-Engine

A simplified Agent Discovery and Usage platform built with Python and FastAPI. This system registers AI agents, enables search functionality, logs interconnect agent usage idempotently, and aggregates usage statistics. It features basic validation, duplicate request handling, and rudimentary keyword extraction for search tags.

## Installation and Running

1. **Prerequisites:** Please ensure you have Python 3.8+ installed.
2. **Install dependencies:**
   ```bash
   pip install fastapi uvicorn pydantic
   ```
3. **Run the application:**
   ```bash
   uvicorn main:app --reload
   ```
4. **API Documentation:**
   Once running, you can view the fully interactive API documentation (Swagger UI) at:
   `http://127.0.0.1:8000/docs`

## Part 5: Short Design Question Responses

**1. How would you extend this system to: support billing without double charging?**
To support billing without double charging, I would decouple usage tracking from the billing engine using an event-driven architecture. The `request_id` serves as a strict idempotency key, enforced by a database with a unique constraint (e.g., PostgreSQL). When usage is logged, the API verifies the uniqueness of the `request_id` and then publishes the event to a message broker (like Kafka). A separate billing service consumes these events and updates the billing ledger within a transactional boundary, checking its own processed-record store. This combination guarantees that even during retries or distributed failures, each usage request translates to exactly one billing charge.

**2. How would you store this data if scale increases (100K agents)?**
Scaling to 100K agents requires migrating away from in-memory structures to handle distinct read/write workloads. For the Agent Registry, a database like PostgreSQL with read replicas (or MongoDB for document flexibility) combined with Redis for caching frequent reads and search results would perform best. For Usage Logging, which demands very high write throughput, I would use a time-series database (like InfluxDB or TimescaleDB) or a big data OLAP database (like ClickHouse) populated via an event stream. These systems are optimized to ingest massive volumes of atomic logs and execute high-speed aggregations for the usage summaries.
