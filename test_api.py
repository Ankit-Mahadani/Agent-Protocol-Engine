"""Comprehensive test suite for all API endpoints."""
import requests
import json

BASE = "http://127.0.0.1:8000"
passed = 0
failed = 0


def test(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {name}")
    else:
        failed += 1
        print(f"  FAIL: {name} -- {detail}")


# ---- Agent Registry ----
print("--- Agent Registry ---")

r = requests.post(f"{BASE}/agents", json={
    "name": "DocParser",
    "description": "Extracts structured data from PDFs",
    "endpoint": "https://api.example.com/parse"
})
test("Add DocParser", r.status_code == 201, f"got {r.status_code}")
data = r.json()
test("Auto-generated tags present", len(data["agent"]["tags"]) > 0, f"tags={data['agent']['tags']}")

r = requests.post(f"{BASE}/agents", json={
    "name": "Summarizer",
    "description": "Summarizes long text documents",
    "endpoint": "https://api.example.com/summarize"
})
test("Add Summarizer", r.status_code == 201, f"got {r.status_code}")

r = requests.post(f"{BASE}/agents", json={
    "name": "DocParser",
    "description": "dup",
    "endpoint": "http://dup.com"
})
test("Duplicate agent -> 409", r.status_code == 409, f"got {r.status_code}")

r = requests.get(f"{BASE}/agents")
test("List agents returns 2", len(r.json()) == 2, f"got {len(r.json())}")

r = requests.get(f"{BASE}/search", params={"q": "pdf"})
test("Search 'pdf' finds DocParser", len(r.json()) == 1 and r.json()[0]["name"] == "DocParser",
     f"got {r.json()}")

r = requests.get(f"{BASE}/search", params={"q": "summariz"})
test("Search 'summariz' finds Summarizer", len(r.json()) == 1, f"got {r.json()}")

r = requests.get(f"{BASE}/search", params={"q": "nonexistent"})
test("Search 'nonexistent' returns empty", len(r.json()) == 0, f"got {r.json()}")


# ---- Usage Logging ----
print()
print("--- Usage Logging ---")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "Summarizer", "units": 10, "request_id": "req001"
})
test("Log usage OK", r.status_code == 200 and r.json()["status"] == "logged",
     f"{r.status_code} {r.json()}")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "Summarizer", "units": 10, "request_id": "req001"
})
test("Duplicate request_id ignored", r.json()["status"] == "ignored", f"{r.json()}")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "Summarizer", "units": 20, "request_id": "req002"
})
test("Second usage logged", r.json()["status"] == "logged", f"{r.json()}")


# ---- Edge Cases (Part 3) ----
print()
print("--- Edge Cases (Data Thinking) ---")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "UnknownBot", "units": 5, "request_id": "req003"
})
test("Unknown target -> 404", r.status_code == 404, f"got {r.status_code}")

r = requests.post(f"{BASE}/usage", json={
    "caller": "Ghost", "target": "Summarizer", "units": 5, "request_id": "req004"
})
test("Unknown caller -> 404", r.status_code == 404, f"got {r.status_code}")

r = requests.post(f"{BASE}/agents", json={
    "name": "", "description": "test", "endpoint": "http://x.com"
})
test("Blank name -> 422", r.status_code == 422, f"got {r.status_code}")

r = requests.post(f"{BASE}/agents", json={
    "name": "Test", "description": "", "endpoint": "http://x.com"
})
test("Blank description -> 422", r.status_code == 422, f"got {r.status_code}")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "Summarizer", "units": -5, "request_id": "neg1"
})
test("Negative units -> 422", r.status_code == 422, f"got {r.status_code}")

r = requests.post(f"{BASE}/usage", json={
    "caller": "DocParser", "target": "Summarizer", "units": 0, "request_id": "zero1"
})
test("Zero units -> 422", r.status_code == 422, f"got {r.status_code}")


# ---- Usage Summary ----
print()
print("--- Usage Summary ---")

r = requests.get(f"{BASE}/usage-summary")
summary = r.json()
test("Summary -> Summarizer=30", summary.get("Summarizer") == 30, f"got {summary}")
test("Summary has no DocParser (not a target)", "DocParser" not in summary, f"got {summary}")


# ---- Final Report ----
print()
print(f"Results: {passed} passed, {failed} failed out of {passed + failed} tests")
