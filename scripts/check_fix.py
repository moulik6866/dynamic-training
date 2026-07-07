"""Check if the _score fix is in the server's loaded module."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import importlib
import backend.routers.runs
importlib.reload(backend.routers.runs)

source = open(os.path.join(os.path.dirname(__file__), "..", "backend", "routers", "runs.py")).read()

# Check for the fix pattern
has_fix = (
    'skip baseline' in source.lower() or
    'model_result["is_baseline"]' in source or
    "model_result['is_baseline']" in source
)
print("Fix in file:", has_fix)

# Show lines around _score and is_baseline
lines = source.split("\n")
for i, line in enumerate(lines):
    if "_score" in line or "is_baseline" in line:
        print(f"  L{i+1}: {line.strip()[:120]}")
