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

## Part 5: Comprehensive Design Architecture Responses

**1. How would you extend this system to: support billing without double charging?**

To ensure guaranteed exactly-once processing and prevent double charging across distributed systems, I would implement an asynchronous, event-driven ledger architecture. 

*   **Strict Idempotency Constraints:** The incoming `request_id` becomes our system-wide idempotency key. Rather than relying on simple logic checks, we create a primary `usage_events` database table with a strict `UNIQUE(request_id)` constraint. If a duplicate request enters, the database natively rejects it via a unique constraint violation, stopping double insertion at the lowest level.
*   **Asynchronous Processing:** The API should not compute billing on the fly. Doing so ties the web request to the latency of the payment system. Instead, the API simply validates the payload, saves the unique raw event, and drops an "Event Logged" message into a durable message queue (like Apache Kafka, AWS SQS, or RabbitMQ). 
*   **Atomic Billing Service (Exactly-Once Semantics):** A standalone Billing Microservice will consume messages from this queue. To prevent double charging if the messaging service accidentally delivers a message twice, the Billing Service initiates a database transaction that:
    1. Checks a local `processed_billing_keys` table for the `request_id`.
    2. If found, it safely ignores the event and acknowledges the message.
    3. If not found, it concurrently adds the charge to the client's account balance, and writes the `request_id` into the `processed_billing_keys` table, committing both actions together atomically. 
*   **Distributed Caching (Redis):** To safeguard the primary DB from lock contention caused by retry storms, an initial high-speed check can be performed against a Redis cluster utilizing `SETNX` (Set if Not eXists) with a 48-hour TTL on the `request_id`. 


**2. How would you store this data if scale increases (100K agents)?**

Scaling to 100,000 agents requires moving away from unified or in-memory data structures and transitioning toward the Command Query Responsibility Segregation (CQRS) pattern, which physically separates read and write workloads.

*   **Agent Registry (Read Intensive):** A system with 100K agents will endure intense search volumes but relatively infrequent profile updates. The base truth should reside in a robust relational database like PostgreSQL. To handle the read load, we would deploy a cluster of Read Replicas behind a load balancer. 
*   **Specialized Search Engine:** SQL standard pattern matching isn't efficient across 100K massive text descriptions. The agent profiles should be continuously synced into a specialized text-search index like Elasticsearch or Typesense. This handles typo-tolerance, heavy tagging, and complex keyword matching in milliseconds.
*   **Caching Strategy:** For standard lookups (`/agents`), responses should be cached heavily at the edge (CDN or Varnish) and in-memory (Redis/Memcached). Cache invalidation will be triggered only on `POST /agents` updates.
*   **Usage Logging (Write Intensive):** The `/usage` endpoints will handle thousands of requests per second. A standard relational DB will crash under this write-lock pressure. We must transition to a Time-Series Database (TSDB) such as InfluxDB, Amazon Timestream, or ClickHouse. These are implicitly designed to ingest high-throughput append-only data grouped by timestamps and tags (e.g., target_id) without locking issues.
*   **Pre-aggregated Materialized Views:** Calculating `usage_summary` on-demand over millions of rows is functionally impossible. Background workers (or stream processors like Apache Flink) should continuously aggregate raw TSDB usage metrics into "hourly" and "daily" summaries. The `/usage-summary` API will then simply fetch from an infinitely smaller, pre-calculated analytics table, offering sub-millisecond response times.
