"""Trigger training via API and poll for completion."""
import json
import time
import requests

BASE = "http://localhost:8000"

# Login
r = requests.post(f"{BASE}/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# Start training for dataset 1
print("Creating training run...")
r = requests.post(f"{BASE}/runs/", json={"dataset_id": 1, "notes": "API training test with session.flush() fix"}, headers=headers)
print(f"Create status: {r.status_code}")
if r.status_code not in (200, 201):
    print("Error:", r.text)
    exit(1)

run = r.json()
run_id = run["id"]
print(f"Run #{run_id} created with status: {run['status']}")

# Poll for completion
print("\nPolling...")
while True:
    r = requests.get(f"{BASE}/runs/{run_id}/status", headers=headers)
    status = r.json()["status"]
    print(f"  Status: {status}")
    if status == "done":
        print("Training completed successfully!")
        break
    elif status == "failed":
        r2 = requests.get(f"{BASE}/runs/{run_id}", headers=headers)
        err = r2.json().get("error_message", "Unknown error")
        print(f"Training FAILED: {err[:500]}")
        break
    time.sleep(5)

# Show models
print("\n=== Models ===")
r = requests.get(f"{BASE}/runs/{run_id}/models", headers=headers)
for m in r.json():
    print(f'  {m["model_type"]}: baseline={m["is_baseline"]}, best={m["is_best"]}')

print("\nDone!")
