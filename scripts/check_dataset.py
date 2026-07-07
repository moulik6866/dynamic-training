"""Check dataset configuration."""
import json
import requests

BASE = "http://localhost:8000"

r = requests.post(BASE + "/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
t = r.json()["access_token"]
h = {"Authorization": f"Bearer {t}"}

r = requests.get(BASE + "/datasets", headers=h)
print("Datasets:")
for ds in r.json():
    print(f"  #{ds['id']}: {ds['filename']}")
    print(f"    target_column: {ds.get('target_column')}")
    print(f"    task_type: {ds.get('task_type')}")
    print(f"    primary_metric: {ds.get('primary_metric')}")
    print(f"    split_strategy: {ds.get('split_strategy')}")
    print(f"    excluded_columns: {ds.get('excluded_columns')}")
    print(f"    status: {ds.get('status')}")
