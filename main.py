from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import re

app = FastAPI()

# In-memory storage structures
agents_db = {}
# Using a set for fast lookup of processed request_ids to ensure idempotency
usage_logs_db = set()
# Dictionary to continuously track usage sum per target
usage_summary_db = {}

# Simple list of stopwords for rudimentary keyword extraction
STOPWORDS = {"a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "with", "from", "of", "is", "are", "it", "this", "that", "extracts", "data"}

# --- Pydantic Models ---

class Agent(BaseModel):
    name: str
    description: str
    endpoint: str
    tags: Optional[List[str]] = []

class Usage(BaseModel):
    caller: str
    target: str
    units: int
    request_id: str

# --- Helper Functions ---

def extract_keywords(text: str) -> List[str]:
    """Simple keyword extraction logic without using an LLM."""
    # Convert to lowercase and get all alphanumeric words
    words = re.findall(r'\b\w+\b', text.lower())
    # Filter out stopwords and ultra-short words
    keywords = list(set([w for w in words if w not in STOPWORDS and len(w) > 2]))
    return keywords

# --- API Endpoints ---

@app.post("/agents", status_code=201)
def add_agent(agent: Agent):
    if not agent.name.strip():
        raise HTTPException(status_code=400, detail="Invalid name")
    if agent.name in agents_db:
        raise HTTPException(status_code=400, detail="Agent already exists")
    
    # Auto-generate tags using simple logic if none are provided
    if not agent.tags:
        agent.tags = extract_keywords(agent.description)
        
    agents_db[agent.name] = agent
    return {"message": "Agent registered successfully", "agent": agent}

@app.get("/agents")
def list_agents():
    # Return all registered agents
    return list(agents_db.values())

@app.get("/search")
def search_agents(q: str):
    q_lower = q.lower()
    results = []
    for agent in agents_db.values():
        if (
            q_lower in agent.name.lower() or 
            q_lower in agent.description.lower() or
            any(q_lower in tag for tag in agent.tags)
        ):
            results.append(agent)
    return results

@app.post("/usage")
def log_usage(usage: Usage):
    if usage.units <= 0:
        raise HTTPException(status_code=400, detail="Units must be positive")
        
    # Check if target & caller agent exists in our registry
    if usage.target not in agents_db:
        raise HTTPException(status_code=404, detail="Target agent not found")
    if usage.caller not in agents_db:
        raise HTTPException(status_code=404, detail="Caller agent not found")
        
    # Data Thinking Handle: duplicate request_id -> ignore second request
    if usage.request_id in usage_logs_db:
        return {"message": "Usage already logged", "status": "ignored"}
        
    # Process new log
    usage_logs_db.add(usage.request_id)
    usage_summary_db[usage.target] = usage_summary_db.get(usage.target, 0) + usage.units
    
    return {"message": "Usage logged successfully", "status": "logged"}

@app.get("/usage-summary")
def get_usage_summary():
    return usage_summary_db
