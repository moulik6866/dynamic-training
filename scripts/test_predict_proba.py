"""Test predict with probabilities."""
import json, os, pandas as pd
import requests

BASE = "http://localhost:8000"
r = requests.post(BASE + "/auth/login", json={"email": "moulikg135@gmail.com", "password": "bikaner123"})
t = r.json()["access_token"]
h = {"Authorization": f"Bearer {t}"}

# Get dataset
r = requests.get(BASE + "/datasets/1", headers=h)
ds = r.json()
profile = json.loads(ds["profile"]) if isinstance(ds["profile"], str) else ds["profile"]
stored_path = profile.get("stored_file_path", "")

df = pd.read_csv(stored_path)
target_col = ds["target_column"]
X = df.drop(columns=[target_col])
sample = X.iloc[0].to_dict()
features = {k: (v if not pd.isna(v) else None) for k, v in sample.items()}

r2 = requests.post(BASE + "/runs/14/predict", json={"features": features}, headers=h)
result = r2.json()
print(f"Prediction: {result['prediction']}")
print(f"Model: {result['model_type']}")
print(f"Probability: {result.get('probability')}")
print("\nFull response:", json.dumps(result, indent=2))
