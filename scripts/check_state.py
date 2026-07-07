"""Check current state."""
import requests

BASE = "http://localhost:8000"

r = requests.post(BASE + "/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
t = r.json()["access_token"]
h = {"Authorization": f"Bearer {t}"}

r2 = requests.get(BASE + "/runs/", headers=h)
print("Runs:")
for run in r2.json():
    rid = run["id"]
    r3 = requests.get(BASE + f"/runs/{rid}/models", headers=h)
    models = [m["model_type"] for m in r3.json()]
    print(f"  #{rid}: status={run['status']}, target={run['target_column']}, models={models}")
    if run.get("error_message"):
        print(f"    ERROR: {run['error_message'][:200]}")
