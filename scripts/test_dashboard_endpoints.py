"""Test all key dashboard API endpoints."""
import json
import requests

BASE = "http://localhost:8000"

# Login
r = requests.post(BASE + "/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
t = r.json()["access_token"]
h = {"Authorization": f"Bearer {t}"}

# Test endpoints for the latest run (14)
tests = [
    ("GET", "/runs/14"),
    ("GET", "/runs/14/status"),
    ("GET", "/runs/14/models"),
    ("GET", "/runs/14/feature-importance"),
    ("GET", "/runs/14/confusion-matrix"),
]

for method, path in tests:
    url = BASE + path
    r = requests.get(url, headers=h)
    status = "OK" if r.status_code == 200 else "FAIL"
    print(f"{status} {method} {path} -> {r.status_code}")
    if r.status_code != 200:
        print(f"  Error: {r.text[:200]}")

# Test predict endpoint - need to provide feature values
print("\n--- Predict Endpoint ---")
# Get the dataset columns first
r = requests.get(BASE + "/datasets/1", headers=h)
if r.status_code == 200:
    ds = r.json()
    profile = json.loads(ds["profile"]) if isinstance(ds["profile"], str) else ds["profile"]
    print(f"Dataset: {ds['filename']}, columns: {len(profile.get('columns', []))}")
    
    # Build sample features from the dataset
    # Get the actual data to pick a sample row
    import pandas as pd
    import os
    
    # Find the file
    stored_path = profile.get("stored_file_path", "")
    if stored_path and os.path.exists(stored_path):
        df = pd.read_csv(stored_path)
        target_col = ds["target_column"]
        X = df.drop(columns=[target_col])
        sample = X.iloc[0].to_dict()
        features = {k: (v if not pd.isna(v) else None) for k, v in sample.items()}
        
        r2 = requests.post(BASE + "/runs/14/predict", json={"features": features}, headers=h)
        if r2.status_code == 200:
            result = r2.json()
            status = "OK"
            print(f"{status} POST /runs/14/predict -> 200")
            print(f"  Prediction: {result.get('prediction', 'N/A')}")
            if "probabilities" in result:
                print(f"  Probabilities: {result['probabilities']}")
        else:
            print(f"FAIL POST /runs/14/predict -> {r2.status_code}")
            print(f"  Error: {r2.text[:500]}")

print("\nAll endpoint checks complete!")
