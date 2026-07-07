"""Script to launch the Streamlit frontend."""

import os
import sys

if __name__ == "__main__":
    # Ensure the project root is in path
    _project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, _project_root)
    os.chdir(_project_root)

    # Launch streamlit - using frontend/app.py now
    os.system(f"{sys.executable} -m streamlit run frontend/app.py")
