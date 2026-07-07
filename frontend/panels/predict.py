"""Page - Predict: dynamic form from column schema, calls API."""

import json
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

# Default number of top features to show interactively
_DEFAULT_TOP_FEATURES = 7


def render(api):
    st.title("Predict")
    st.markdown("Make predictions using the best model from a completed run.")

    runs = api.list_runs()
    done_runs = [r for r in runs if r["status"] == "done"]
    if not done_runs:
        st.info("No completed runs available. Complete training first.")
        return

    # Select run
    run_options = {
        f"Run #{r['id']} - {r['target_column']} ({r['created_at'][:10]})": r["id"]
        for r in done_runs
    }
    selected_label = st.selectbox("Select a trained model (run)", list(run_options.keys()), key="predict_run")
    run_id = run_options[selected_label]

    run = api.get_run(run_id)
    models = api.get_run_models(run_id)
    best = next((m for m in models if m.get("is_best")), models[0] if models else None)

    if not best:
        st.warning("No models found for this run.")
        return

    model_label = best.get("model_label", best["model_type"])
    st.success(f"Using model: **{model_label}**")
    st.caption(f"Task: {run.get('task_type')} | Metric: {run.get('metric')}")

    # ── Load column info for form generation ───────────────────────────────
    ds_id = run.get("dataset_id")
    if not ds_id:
        st.error("No dataset associated with this run.")
        return

    try:
        columns_info = api.get_columns_info(ds_id)
    except Exception as e:
        st.error(f"Could not load column info: {e}")
        return

    excluded = columns_info.get("excluded_columns", [])
    target_col = columns_info.get("target_column", "")
    feature_cols = [c for c in columns_info["columns"]
                    if c["name"] not in excluded and c["name"] != target_col]

    if not feature_cols:
        st.error("No feature columns available for prediction.")
        return

    # ── Get feature importance to rank columns ─────────────────────────────
    ranked_cols, feature_importance_map = _get_ranked_features(api, run_id, feature_cols)
    n_features = len(ranked_cols)

    # ── Number of top features to show ─────────────────────────────────────
    max_show = min(n_features, max(_DEFAULT_TOP_FEATURES, 5))
    n_top = st.slider(
        "Number of important features to show",
        min_value=1,
        max_value=n_features,
        value=min(max_show, n_features),
        help=f"Only the top-N most important features will be shown as inputs. "
             f"The rest will be auto-filled with defaults.",
    )

    top_features = ranked_cols[:n_top]
    auto_features = ranked_cols[n_top:]

    # ── Build default values for ALL features ──────────────────────────────
    all_defaults = _build_defaults(ranked_cols, columns_info)

    # ── Dynamic Form ──────────────────────────────────────────────────────
    st.subheader("Enter Feature Values")

    with st.form("predict_form"):
        input_values = {}
        cols_per_row = 3

        # Show top important features as interactive inputs
        if top_features:
            st.markdown("**Key features (most important):**")
            col_widgets = st.columns(cols_per_row)
            for i, col_info in enumerate(top_features):
                col_name = col_info["name"]
                col_idx = i % cols_per_row
                with col_widgets[col_idx]:
                    _render_input_widget(col_info, input_values, default_val=all_defaults.get(col_name))

        # Auto-filled features -- in an expander
        if auto_features:
            with st.expander(f"Additional features ({len(auto_features)} auto-filled)", expanded=False):
                st.caption("These less-important features have been filled with defaults. Override if needed.")
                col_widgets2 = st.columns(cols_per_row)
                for i, col_info in enumerate(auto_features):
                    col_name = col_info["name"]
                    col_idx = i % cols_per_row
                    with col_widgets2[col_idx]:
                        _render_input_widget(col_info, input_values, default_val=all_defaults.get(col_name))

        # ── Submit ─────────────────────────────────────────────────────────
        submitted = st.form_submit_button("Predict", type="primary", use_container_width=True)

    # ── Handle prediction submission ───────────────────────────────────────
    if submitted:
        with st.spinner("Making prediction..."):
            try:
                result = api.predict(run_id, input_values)
                # Persist in session state so the result survives reruns
                st.session_state["pred_result"] = result
                st.session_state["pred_run"] = run
                st.session_state["pred_model"] = best
                st.session_state["pred_features"] = input_values
                st.session_state["pred_success_msg"] = None
                st.session_state["pred_error_msg"] = None
            except Exception as e:
                st.session_state["pred_result"] = None
                st.session_state["pred_error_msg"] = str(e)

    # ── Display result from session state (persists across reruns) ─────────
    if st.session_state.get("pred_result"):
        _display_result(
            st.session_state["pred_result"],
            st.session_state.get("pred_run", run),
            st.session_state.get("pred_model", best),
            st.session_state.get("pred_features", {}),
            api=api,
        )
    elif st.session_state.get("pred_error_msg"):
        st.error(f"Prediction failed: {st.session_state['pred_error_msg']}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Helper functions
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _get_ranked_features(api, run_id: int, feature_cols: list[dict]):
    """Fetch feature importance and return (ranked_cols, importance_map).

    Falls back to original order if importance is unavailable.
    """
    importance_map = {}
    try:
        fi_data = api.get_feature_importance(run_id)
        importance_map = fi_data.get("feature_importance") or {}
    except Exception:
        importance_map = {}

    # Build a lookup by column name
    col_by_name = {c["name"]: c for c in feature_cols}

    if importance_map:
        # Sort by absolute importance descending
        ranked_names = sorted(
            importance_map.keys(),
            key=lambda n: abs(importance_map.get(n, 0)),
            reverse=True,
        )
        # Only keep names that are actually in the feature columns
        ranked_names = [n for n in ranked_names if n in col_by_name]
        # Append any columns not in importance map at the end
        missing = [c["name"] for c in feature_cols if c["name"] not in ranked_names]
        ranked_names.extend(missing)
    else:
        ranked_names = [c["name"] for c in feature_cols]

    ranked_cols = [col_by_name[n] for n in ranked_names]
    return ranked_cols, importance_map


def _build_defaults(feature_cols: list[dict], columns_info: dict) -> dict:
    """Build a dict of {col_name: default_value} from column info."""
    defaults = {}
    for col_info in feature_cols:
        col_name = col_info["name"]
        dtype = col_info.get("dtype", "object")
        is_numeric = col_info.get("is_numeric", False) or dtype.startswith(("int", "float"))
        is_datetime = col_info.get("is_datetime", False)

        if "datetime" in dtype.lower() or is_datetime:
            defaults[col_name] = None
        elif is_numeric:
            defaults[col_name] = col_info.get("median") or col_info.get("mean") or 0.0
        else:
            sample_vals = col_info.get("sample_values", [])
            defaults[col_name] = str(sample_vals[0]) if sample_vals else ""
    return defaults


def _render_input_widget(col_info: dict, input_values: dict, default_val=None):
    """Render the appropriate Streamlit input widget for a feature column."""
    col_name = col_info["name"]
    dtype = col_info.get("dtype", "object")
    n_unique = col_info.get("n_unique", 0)
    is_numeric = col_info.get("is_numeric", False) or dtype.startswith(("int", "float"))
    is_datetime = col_info.get("is_datetime", False)

    if "datetime" in dtype.lower() or is_datetime:
        input_values[col_name] = st.date_input(
            f"[Date] {col_name}",
            value=default_val if default_val is not None else pd.Timestamp.now().date(),
            help=f"Datetime feature",
        )

    elif is_numeric and n_unique > 15:
        default = default_val if default_val is not None else (col_info.get("mean") or col_info.get("median") or 0)
        min_val = col_info.get("min")
        max_val = col_info.get("max")

        # Detect integer type for step=1 and no decimal display
        is_integer = dtype.startswith(("int", "Int")) or (isinstance(default, float) and default == int(default))

        if min_val is not None and max_val is not None:
            kwargs = dict(
                value=int(default) if is_integer else float(default),
                min_value=int(min_val) if is_integer else float(min_val),
                max_value=int(max_val) if is_integer else float(max_val),
                help=f"Range: [{min_val:.2f}, {max_val:.2f}]",
            )
            if is_integer:
                kwargs["step"] = 1
                kwargs["format"] = "%d"
            input_values[col_name] = st.number_input(f"{col_name}", **kwargs)
        else:
            kwargs = dict(
                value=int(default) if is_integer else (float(default) if default else 0.0),
                help="Numeric feature",
            )
            if is_integer:
                kwargs["step"] = 1
                kwargs["format"] = "%d"
            input_values[col_name] = st.number_input(f"{col_name}", **kwargs)

    else:
        sample_vals = col_info.get("sample_values", [])
        default = default_val if default_val is not None else (str(sample_vals[0]) if sample_vals else "")
        if sample_vals:
            str_vals = sorted([str(v) for v in sample_vals])
            default_idx = str_vals.index(str(default)) if str(default) in str_vals else 0
            input_values[col_name] = st.selectbox(
                f"{col_name}",
                str_vals,
                index=default_idx,
                help=f"Unique values: {n_unique}",
            )
        else:
            input_values[col_name] = st.text_input(
                f"{col_name}",
                value=str(default),
                help="Text feature",
            )


def _display_result(result: dict, run: dict, model: dict, features: dict = None, api=None):
    """Show prediction result with supporting context."""

    st.markdown("## Prediction Result")

    task_type = run.get("task_type", "classification")
    prediction = result.get("prediction")
    probability = result.get("probability")

    # Main prediction display
    target_label = run.get("target_column", "Target")

    if task_type == "classification":
        if probability:
            st.markdown(f"### Predicted {target_label}: **{prediction}**")
            st.markdown(f"#### {target_label} - Class Probabilities")

            # Handle both list format and dict {label: prob} format
            if isinstance(probability, dict):
                prob_df = pd.DataFrame([
                    {target_label: str(k), "Probability": float(v)}
                    for k, v in probability.items()
                ])
            elif isinstance(probability, list) and len(probability) >= 2:
                labels = [f"{target_label}: {i}" for i in range(len(probability))]
                prob_df = pd.DataFrame({
                    target_label: labels,
                    "Probability": probability,
                })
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
        # Regression
        st.markdown(f"### Predicted Value: **{prediction}**")
        try:
            metrics = model.get("metrics") or {}
            y_true_sample = metrics.get("y_true_sample")
            if y_true_sample:
                all_vals = y_true_sample + [prediction]
                fig = px.histogram(
                    x=all_vals, nbins=50,
                    title="Prediction vs Training Distribution",
                    labels={"x": "Target Value"},
                )
                fig.add_vline(x=prediction, line_dash="dash", line_color="red",
                              annotation_text=f"Prediction: {prediction:.2f}")
                fig.update_layout(dragmode="pan")
                st.plotly_chart(fig, use_container_width=True)
        except Exception:
            pass

    # ── Save Model button ────────────────────────────────────────────────────
    model_id = result.get("model_id")
    if api and model_id:
        st.divider()
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown("#### Save this model for quick future predictions?")
            st.caption("Saved models appear in the 'Saved Models' page - you can predict without going through a run.")
        with col2:
            if st.button("Save Model", type="primary", use_container_width=True, key=f"save_model_{model_id}"):
                try:
                    api.save_model(model_id)
                    st.session_state["pred_success_msg"] = "Model saved! Go to 'Saved Models' to use it."
                except Exception as e:
                    st.session_state["pred_error_msg"] = f"Failed to save: {e}"

        # Show persistent save feedback
        if st.session_state.get("pred_success_msg"):
            st.success(st.session_state["pred_success_msg"])
        if st.session_state.get("pred_error_msg"):
            st.error(st.session_state["pred_error_msg"])

    # Supporting info
    with st.expander("Prediction Details", expanded=False):
        st.json({
            "model": result.get("model_type"),
            "run_id": result.get("run_id"),
            "features": features or {},
        })
