from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, field_validator
from typing import List, Optional
import re
import sqlite3
import json

app = FastAPI(
    title="Agent Discovery & Usage Platform",
    description="A simplified system for registering agents, enabling search, and tracking usage.",
    version="1.0.0",
)

DATABASE = "agents.db"

# ---------------------------------------------------------------------------
# SQLite database initialisation
# ---------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    """Return a new SQLite connection with row-factory enabled."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")       # better concurrent reads
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create tables if they don't already exist (runs once at startup)."""
    conn = get_db()
    cursor = conn.cursor()

    # Agents table — name is the primary key (unique by definition)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agents (
            name        TEXT PRIMARY KEY,
            description TEXT NOT NULL,
            endpoint    TEXT NOT NULL,
            tags        TEXT NOT NULL DEFAULT '[]'
        )
    """)

    # Usage logs — request_id has a UNIQUE constraint for idempotency
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usage_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            caller      TEXT NOT NULL,
            target      TEXT NOT NULL,
            units       INTEGER NOT NULL,
            request_id  TEXT NOT NULL UNIQUE,
            FOREIGN KEY (caller) REFERENCES agents(name),
            FOREIGN KEY (target) REFERENCES agents(name)
        )
    """)

    conn.commit()
    conn.close()


# Create tables on module load / server start
init_db()

# ---------------------------------------------------------------------------
# Stopwords for keyword extraction (Option B – no LLM)
# ---------------------------------------------------------------------------
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "with", "from", "of", "is", "are", "it", "its", "this", "that", "be",
    "was", "were", "been", "being", "have", "has", "had", "do", "does",
    "did", "will", "would", "shall", "should", "may", "might", "can",
    "could", "not", "no", "so", "if", "by", "as", "into", "about",
    "than", "then", "also", "very", "just", "all", "any", "each",
    "every", "both", "few", "more", "most", "other", "some", "such",
    "only", "own", "same", "too", "our", "out", "up",
}

# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class AgentCreate(BaseModel):
    """Schema for the POST /agents request body."""
    name: str
    description: str
    endpoint: str
    tags: Optional[List[str]] = None          # None avoids mutable-default bug

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name must not be blank")
        return v.strip()

    @field_validator("description")
    @classmethod
    def description_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("description must not be blank")
        return v.strip()

    @field_validator("endpoint")
    @classmethod
    def endpoint_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("endpoint must not be blank")
        return v.strip()


class UsageCreate(BaseModel):
    """Schema for the POST /usage request body."""
    caller: str
    target: str
    units: int
    request_id: str

    @field_validator("caller", "target", "request_id")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("field must not be blank")
        return v.strip()

    @field_validator("units")
    @classmethod
    def units_must_be_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("units must be a positive integer")
        return v

# ---------------------------------------------------------------------------
# Helper – simple keyword extraction (Part 4, Option B)
# ---------------------------------------------------------------------------

def extract_keywords(text: str) -> List[str]:
    """
    Extract meaningful keywords from a description string.
    Uses regex tokenisation + stopword filtering.  No LLM required.
    """
    words = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    keywords = sorted(set(w for w in words if w not in STOPWORDS and len(w) > 2))
    return keywords


# ---------------------------------------------------------------------------
# Helper – convert a DB row to a dict matching the API response shape
# ---------------------------------------------------------------------------

def row_to_agent_dict(row: sqlite3.Row) -> dict:
    """Convert an agents table row into the JSON-friendly dict format."""
    return {
        "name": row["name"],
        "description": row["description"],
        "endpoint": row["endpoint"],
        "tags": json.loads(row["tags"]),
    }

# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

# ---- Part 1: Agent Registry -----------------------------------------------

@app.post("/agents", status_code=201)
def add_agent(agent: AgentCreate):
    """Register a new agent.  Duplicate names are rejected (UNIQUE PK)."""
    # Auto-generate tags via keyword extraction when none provided
    if not agent.tags:
        agent.tags = extract_keywords(agent.description)

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO agents (name, description, endpoint, tags) VALUES (?, ?, ?, ?)",
            (agent.name, agent.description, agent.endpoint, json.dumps(agent.tags)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Agent with this name already exists")
    finally:
        conn.close()

    return {"message": "Agent registered successfully", "agent": agent}


@app.get("/agents")
def list_agents():
    """Return every registered agent."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM agents").fetchall()
    conn.close()
    return [row_to_agent_dict(r) for r in rows]


@app.get("/search")
def search_agents(q: str = Query(..., min_length=1, description="Search query")):
    """
    Search agents by name, description, or tags (case-insensitive).
    Uses SQL LIKE for name/description and an in-app tag check.
    """
    q_lower = q.lower()
    like_pattern = f"%{q_lower}%"

    conn = get_db()
    # SQLite LIKE is case-insensitive for ASCII by default
    rows = conn.execute(
        "SELECT * FROM agents WHERE LOWER(name) LIKE ? OR LOWER(description) LIKE ?",
        (like_pattern, like_pattern),
    ).fetchall()
    conn.close()

    # Also check tags (stored as JSON array) — grab any remaining agents
    # whose tags match but name/description didn't
    matched_names = {r["name"] for r in rows}
    results = [row_to_agent_dict(r) for r in rows]

    # Secondary pass: check tags for agents not already in results
    conn = get_db()
    all_rows = conn.execute("SELECT * FROM agents WHERE name NOT IN ({})".format(
        ",".join("?" for _ in matched_names)
    ), tuple(matched_names)).fetchall() if matched_names else conn.execute("SELECT * FROM agents").fetchall()
    conn.close()

    for r in all_rows:
        tags = json.loads(r["tags"])
        if any(q_lower in tag for tag in tags):
            results.append(row_to_agent_dict(r))

    return results

# ---- Part 2 & 3: Usage Logging + Data Thinking ----------------------------

@app.post("/usage")
def log_usage(usage: UsageCreate):
    """
    Log usage between two agents (persisted to SQLite).

    Data-thinking rules enforced:
    • Unknown target/caller agent → 404 error
    • Duplicate request_id        → silently ignored (UNIQUE constraint)
    • Missing / invalid fields    → 422 validation error (Pydantic)
    """
    conn = get_db()

    # Check target agent exists
    target_row = conn.execute("SELECT 1 FROM agents WHERE name = ?", (usage.target,)).fetchone()
    if not target_row:
        conn.close()
        raise HTTPException(status_code=404, detail="Target agent not found")

    # Check caller agent exists
    caller_row = conn.execute("SELECT 1 FROM agents WHERE name = ?", (usage.caller,)).fetchone()
    if not caller_row:
        conn.close()
        raise HTTPException(status_code=404, detail="Caller agent not found")

    # Attempt insert — UNIQUE constraint on request_id handles idempotency
    try:
        conn.execute(
            "INSERT INTO usage_logs (caller, target, units, request_id) VALUES (?, ?, ?, ?)",
            (usage.caller, usage.target, usage.units, usage.request_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return {"message": "Duplicate request_id — usage already logged", "status": "ignored"}
    finally:
        conn.close()

    return {"message": "Usage logged successfully", "status": "logged"}


@app.get("/usage-summary")
def get_usage_summary():
    """Return total usage units per target agent (aggregated from SQLite)."""
    conn = get_db()
    rows = conn.execute(
        "SELECT target, SUM(units) AS total_units FROM usage_logs GROUP BY target"
    ).fetchall()
    conn.close()
    return {row["target"]: row["total_units"] for row in rows}
