"""Trigger a training run for dataset #1 and poll until done."""
import sys, os, json, time, glob, requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = "http://localhost:8000"

# 1. Login
r = requests.post(f"{BASE}/auth/login", json={
    "email": "moulikg135@gmail.com",
    "password": "bikaner123",
})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
print("Logged in OK")

# 2. Create a training run
r = requests.post(f"{BASE}/runs/", json={"dataset_id": 1}, headers=headers)
run = r.json()
run_id = run["id"]
print(f"Run #{run_id} created - status: {run['status']}")

# 3. Poll status
while True:
    time.sleep(3)
    r = requests.get(f"{BASE}/runs/{run_id}/status", headers=headers)
    status = r.json()
    s = status["status"]
    print(f"  Status: {s}", end="")
    if status.get("error_message"):
        print(f" - {status['error_message']}")
    else:
        print()
    if s in ("done", "failed"):
        break

# 4. Show results
print()
if s == "done":
    r = requests.get(f"{BASE}/runs/{run_id}/models", headers=headers)
    models = r.json()
    print(f"Models saved: {len(models)}")
    for m in models:
        print(f"  #{m['id']}: {m['model_type']} - is_baseline={m['is_baseline']}, is_best={m['is_best']}")
        if m.get("metrics"):
            print(f"    Metrics: accuracy={m['metrics'].get('accuracy')}, f1={m['metrics'].get('f1')}")

    # 5. Check artifact files
    artifacts_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "artifacts")
    files = glob.glob(os.path.join(artifacts_dir, "*.joblib"))
    print(f"\nArtifact files: {len(files)}")
    for f in sorted(files):
        size_kb = os.path.getsize(f) / 1024
        print(f"  {os.path.basename(f)} ({size_kb:.1f} KB)")
else:
    # Get full error
    r = requests.get(f"{BASE}/runs/{run_id}", headers=headers)
    run_data = r.json()
    print(f"Run failed: {run_data.get('error_message', 'Unknown error')}")
