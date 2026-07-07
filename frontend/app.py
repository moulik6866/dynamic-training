"""Main Streamlit app — auth gate, session persistence across refresh, and page router."""

import os
import sys

import streamlit as st

# Ensure the project root is in path
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from frontend.api import ApiClient


st.set_page_config(
    page_title="ML Dashboard",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main():
    # Initialize API client in session state
    if "api" not in st.session_state:
        st.session_state.api = ApiClient()

    api: ApiClient = st.session_state.api

    # ── Session recovery on page refresh ──────────────────────────────────────
    # st.session_state gets wiped on hard refresh, but st.query_params persists.
    # We store the JWT in a query param and restore it on reload.
    if "user" not in st.session_state:
        params = st.query_params.get_all("_jwt")
        if params:
            token = params[0]
            # Remove JWT from URL immediately after reading it
            del st.query_params["_jwt"]
            try:
                api.set_token(token)
                user_info = api.get_me()
                st.session_state.user = user_info
                st.rerun()
            except Exception:
                # Token expired or invalid — silently fall through to login
                pass

    # ── Auth gate ────────────────────────────────────────────────────────────
    if "user" not in st.session_state:
        _render_auth_page(api)
        return

    # ── Sidebar navigation ───────────────────────────────────────────────────
    with st.sidebar:
        st.markdown(f"**User: {st.session_state.user['email']}**")
        st.divider()

        page = st.radio(
            "Navigation",
            [
                "Phase 0: Configure Dataset",
                "Data Overview",
                "Model Comparison",
                "Best Model Deep-dive",
                "Predict",
                "Saved Models",
                "Ask AI",
            ],
            key="nav_radio",
        )

        st.divider()
        if st.button("Logout", use_container_width=True):
            for key in ["user", "api", "selected_dataset", "selected_run"]:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()

    # ── Page router ──────────────────────────────────────────────────────────
    if page == "Phase 0: Configure Dataset":
        from frontend.panels.phase0_define import render
        render(api)
    elif page == "Data Overview":
        from frontend.panels.data_overview import render
        render(api)
    elif page == "Model Comparison":
        from frontend.panels.model_comparison import render
        render(api)
    elif page == "Best Model Deep-dive":
        from frontend.panels.best_model_deepdive import render
        render(api)
    elif page == "Predict":
        from frontend.panels.predict import render
        render(api)
    elif page == "Saved Models":
        from frontend.panels.saved_models import render
        render(api)
    elif page == "Ask AI":
        from frontend.panels.ask_ai import render
        render(api)


def _render_auth_page(api: ApiClient):
    """Login / Signup page."""
    st.title("ML Dashboard")
    st.markdown("---")

    tab1, tab2 = st.tabs(["Login", "Sign Up"])

    with tab1:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)
            if submitted:
                try:
                    token = api.login(email, password)
                    user_info = api.get_me()
                    st.session_state.user = user_info
                    # Store JWT in query param so it survives hard refresh
                    st.query_params["_jwt"] = token
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    with tab2:
        with st.form("signup_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            confirm = st.text_input("Confirm Password", type="password")
            submitted = st.form_submit_button("Sign Up", use_container_width=True)
            if submitted:
                if password != confirm:
                    st.error("Passwords do not match")
                else:
                    try:
                        api.signup(email, password)
                        st.success("Account created! Please log in.")
                    except Exception as e:
                        st.error(str(e))


if __name__ == "__main__":
    main()
