"""Page - Saved Models & Quick Predict: list saved models, predict without a run."""

import streamlit as st
import pandas as pd
import plotly.express as px

from frontend.panels.predict import _render_input_widget, _build_defaults, _get_ranked_features

_DEFAULT_TOP_FEATURES = 7


def render(api):
    st.title("Saved Models & Quick Predict")
    st.markdown("Your bookmarked models - predict directly without re-selecting a run.")

    saved = api.get_saved_models()
    if not saved:
        st.info("No saved models yet. After making a prediction, save the model for quick reuse.")
        return

    # Let user pick a saved model
    model_options = {
        f"{m['model_label'] or m['model_type']} - {m['dataset_filename']} ({m['target_column']}, {m['task_type']})": m["id"]
        for m in saved
    }
    selected_label = st.selectbox("Select a saved model", list(model_options.keys()), key="saved_model_sel")
    model_id = model_options[selected_label]

    # Find the selected model data
    selected = next(m for m in saved if m["id"] == model_id)

    st.success(f"Using saved model: **{selected.get('model_label', selected['model_type'])}**")
    st.caption(f"Dataset: {selected['dataset_filename']} | Target: {selected['target_column']} | Task: {selected['task_type']}")

    # Show key metrics
    metrics = selected.get("metrics") or {}
    metric_labels = {
        "accuracy": "Accuracy", "f1": "F1", "roc_auc": "ROC-AUC",
        "precision": "Precision", "recall": "Recall",
        "rmse": "RMSE", "mae": "MAE", "r2": "R2",
    }
    metric_cols = st.columns(4)
    shown = 0
    for k, label in metric_labels.items():
        v = metrics.get(k)
        if v is not None and shown < 4:
            metric_cols[shown].metric(label, round(v, 4) if isinstance(v, float) else v)
            shown += 1

    st.divider()

    # ── Load column info ──────────────────────────────────────────────────
    # Get the model's expected column order from the artifact
    try:
        schema = api.get_model_schema(model_id)
    except Exception as e:
        st.error(f"Could not load model schema: {e}")
        return

    artifact_col_names = [c["name"] for c in schema["columns"]]
    if not artifact_col_names:
        st.error("No feature columns available for this model.")
        return

    # Get rich column info from the dataset (for proper widget rendering)
    ds_id = selected.get("dataset_id")
    if not ds_id:
        st.error("No dataset associated with this model.")
        return

    try:
        columns_info = api.get_columns_info(ds_id)
    except Exception as e:
        st.error(f"Could not load dataset column info: {e}")
        return

    # Build a lookup of column name -> rich info from the dataset
    rich_col_map = {c["name"]: c for c in columns_info["columns"]}

    # Build feature_cols list: use artifact column order, enrich with dataset info
    feature_cols = []
    for name in artifact_col_names:
        if name in rich_col_map:
            feature_cols.append(rich_col_map[name])
        else:
            # Fallback basic info for columns not found in dataset
            feature_cols.append({
                "name": name,
                "dtype": "object",
                "n_unique": 0,
                "sample_values": [],
                "is_numeric": False,
                "is_datetime": False,
            })

    if not feature_cols:
        st.error("No feature columns available for prediction.")
        return

    # ── Get feature importance to rank columns ─────────────────────────────
    ranked_cols, importance_map = _get_ranked_features(api, selected.get("run_id"), feature_cols)
    n_features = len(ranked_cols)

    # ── Number of top features to show ─────────────────────────────────────
    max_show = min(n_features, max(_DEFAULT_TOP_FEATURES, 5))
    n_top = st.slider(
        "Number of important features to show",
        min_value=1,
        max_value=n_features,
        value=min(max_show, n_features),
        help=f"Only the top-N most important features will be shown. "
             f"The rest are auto-filled with defaults.",
    )

    top_features = ranked_cols[:n_top]
    auto_features = ranked_cols[n_top:]

    # ── Build default values for ALL features (top + auto) ────────────────
    all_defaults = _build_defaults(ranked_cols, columns_info)

    # ── Dynamic Form ──────────────────────────────────────────────────────
    st.subheader("Enter Feature Values")

    with st.form("saved_predict_form"):
        input_values = {}
        cols_per_row = 3

        # Show top important features as interactive inputs
        if top_features:
            st.markdown("**Key features (most important):**")
            col_widgets = st.columns(cols_per_row)
            for i, col_info in enumerate(top_features):
                col_idx = i % cols_per_row
                with col_widgets[col_idx]:
                    _render_input_widget(col_info, input_values, default_val=all_defaults.get(col_info["name"]))

        # Auto-filled features -- in an expander
        if auto_features:
            with st.expander(f"Additional features ({len(auto_features)} auto-filled)", expanded=False):
                st.caption("These less-important features have been filled with defaults. Override if needed.")
                col_widgets2 = st.columns(cols_per_row)
                for i, col_info in enumerate(auto_features):
                    col_idx = i % cols_per_row
                    with col_widgets2[col_idx]:
                        _render_input_widget(col_info, input_values, default_val=all_defaults.get(col_info["name"]))

        submitted = st.form_submit_button("Predict", type="primary", use_container_width=True)

    # ── Handle prediction submission ───────────────────────────────────────
    if submitted:
        with st.spinner("Making prediction..."):
            try:
                result = api.predict_with_model(model_id, input_values)
                st.session_state["saved_pred_result"] = result
                st.session_state["saved_pred_model"] = selected
                st.session_state["saved_pred_features"] = input_values
            except Exception as e:
                st.session_state["saved_pred_result"] = None
                st.error(f"Prediction failed: {e}")

    # ── Display result from session state (persists across reruns) ─────────
    if st.session_state.get("saved_pred_result"):
        _display_saved_result(
            st.session_state["saved_pred_result"],
            st.session_state.get("saved_pred_model", selected),
            st.session_state.get("saved_pred_features", {}),
            api=api,
            model_id=model_id,
        )


def _display_saved_result(result: dict, model: dict, features: dict = None, api=None, model_id=None):
    """Show prediction result for a saved model."""
    st.markdown("## Prediction Result")

    task_type = model.get("task_type", "classification")
    prediction = result.get("prediction")
    probability = result.get("probability")
    target_label = model.get("target_column", "Class")

    if task_type == "classification":
        if probability:
            st.markdown(f"### Predicted {target_label}: **{prediction}**")
            st.markdown(f"#### {target_label} - Probabilities")

            if isinstance(probability, dict):
                prob_df = pd.DataFrame([
                    {target_label: str(k), "Probability": float(v)}
                    for k, v in probability.items()
                ])
            elif isinstance(probability, list) and len(probability) >= 2:
                labels = [f"{target_label}: {i}" for i in range(len(probability))]
                prob_df = pd.DataFrame({target_label: labels, "Probability": probability})
            else:
                prob_df = None

            if prob_df is not None:
                fig = px.bar(
                    prob_df, x=target_label, y="Probability",
                    text_auto=".2%",
                    color="Probability",
                    color_continuous_scale="Blues",
                    title=f"{target_label} - Prediction Probabilities",
                )
                fig.update_layout(dragmode="pan", yaxis_range=[0, 1])
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.markdown(f"### Predicted {target_label}: **{prediction}**")
    else:
        st.markdown(f"### Predicted Value: **{prediction}**")

    with st.expander("Prediction Details", expanded=False):
        st.json({
            "model": result.get("model_type"),
            "model_id": result.get("model_id"),
            "features": features or {},
        })
