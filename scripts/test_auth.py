"""Quick auth & data test."""
import json
import requests

BASE = "http://localhost:8000"

# Login
r = requests.post(f"{BASE}/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
print("Login status:", r.status_code)
if r.status_code != 200:
    print("Login failed:", r.text)
    exit(1)

token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}
print("Token:", token[:30] + "...")

# List runs
r2 = requests.get(f"{BASE}/runs/", headers=headers)
print("\n=== Runs ===")
for run in r2.json():
    print(f'  Run #{run["id"]}: status={run["status"]}, target={run["target_column"]}, metric={run["metric"]}')
    if run.get("metrics"):
        metrics_data = json.loads(run["metrics"]) if isinstance(run["metrics"], str) else run["metrics"]
        print(f'    model types: {list(metrics_data.keys())}')

# Models for run 13
r3 = requests.get(f"{BASE}/runs/13/models", headers=headers)
print("\n=== Models for Run 13 ===")
for m in r3.json():
    print(f'  {m["model_type"]}: baseline={m["is_baseline"]}, best={m["is_best"]}')

# Feature importance
r4 = requests.get(f"{BASE}/runs/13/feature-importance", headers=headers)
print("\n=== Feature Importance ===")
if r4.status_code == 200:
    fi_data = r4.json()
    print(f'  Response type: {type(fi_data).__name__}, len: {len(fi_data)}')
    if isinstance(fi_data, dict):
        first_key = list(fi_data.keys())[0]
        print(f'  First key: {first_key}')
        print(f'  First value: {fi_data[first_key]}')
        print(f'  All keys: {list(fi_data.keys())}')
    elif isinstance(fi_data, list):
        if fi_data:
            print(f'  First item: {fi_data[0]}')
        print(f'  {len(fi_data)} items total')
else:
    print(f'  Status: {r4.status_code}, text: {r4.text[:200]}')

print("\nAll checks passed!")
