"""Phase 0 — Define everything via clickable options before any ML code."""

import json
import os
import tempfile

import streamlit as st
import pandas as pd
import numpy as np


def render(api):
    st.title("Phase 0: Configure Dataset")
    st.markdown("Define your dataset and ML task before any training begins.")

    # ── Step 1: Upload or select a dataset ────────────────────────────────────
    datasets = api.list_datasets()

    # Upload section — always visible in an expander, separate from selectbox
    with st.expander("Upload new dataset", expanded=len(datasets) == 0):
        uploaded = st.file_uploader("Choose CSV or Excel", type=["csv", "xlsx", "xls"],
                                     key="phase0_upload")
        if uploaded:
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded.name)[1]) as tmp:
                tmp.write(uploaded.getvalue())
                tmp_path = tmp.name
            try:
                ds = api.upload_dataset(tmp_path, original_filename=uploaded.name)
                st.success(f"Uploaded: {uploaded.name}")
                st.session_state.selected_dataset = ds["id"]
                # Clear file uploader state so it doesn't re-trigger on rerun
                if "phase0_upload" in st.session_state:
                    del st.session_state["phase0_upload"]
                st.rerun()
            except Exception as e:
                st.error(str(e))
            finally:
                os.unlink(tmp_path)

    # Select existing dataset
    if not datasets:
        st.warning("No datasets yet. Upload one above.")
        st.stop()

    # Determine default selection index
    default_index = 0
    if "selected_dataset" in st.session_state:
        ids = [d["id"] for d in datasets]
        if st.session_state.selected_dataset in ids:
            default_index = ids.index(st.session_state.selected_dataset)

    ds_options = {f"{d['filename']} (id={d['id']})": d["id"] for d in datasets}
    selected_label = st.selectbox(
        "Select a dataset",
        list(ds_options.keys()),
        index=default_index,
        key="phase0_ds_sel",
    )
    dataset_id = ds_options[selected_label]
    st.session_state.selected_dataset = dataset_id

    # Load dataset details — with error handling
    try:
        ds = api.get_dataset(dataset_id)
        preview = api.preview_dataset(dataset_id, n=20)
        columns_info = api.get_columns_info(dataset_id)
    except Exception as e:
        st.error(f"Failed to load dataset (id={dataset_id}): {e}. It may be corrupted. Try uploading again.")
        st.stop()

    if not columns_info or not columns_info.get("columns"):
        st.error("Dataset has no columns. Please upload a valid CSV/Excel file.")
        st.stop()

    col_data = {c["name"]: c for c in columns_info["columns"]}

    # Parse excluded_columns from dataset (stored as JSON string)
    _raw_excluded = ds.get("excluded_columns")
    parsed_excluded: list = []
    if _raw_excluded:
        try:
            parsed_excluded = json.loads(_raw_excluded) if isinstance(_raw_excluded, str) else _raw_excluded
        except (json.JSONDecodeError, TypeError):
            parsed_excluded = []
    # Safety: ensure it's always a list (json.loads("null") returns None)
    if parsed_excluded is None:
        parsed_excluded = []

    # Show preview
    with st.expander("Dataset Preview", expanded=False):
        if preview:
            df_preview = pd.DataFrame(preview["rows"])
            st.dataframe(df_preview, use_container_width=True)
            st.caption(f"Columns: {len(preview['columns'])} | Showing first {len(df_preview)} rows")

    is_configured = all([
        ds.get("target_column"),
        ds.get("task_type"),
        ds.get("primary_metric"),
        ds.get("split_strategy"),
    ])

    if is_configured:
        st.success("This dataset is already configured. You can modify settings below.")
    else:
        st.warning("This dataset needs to be configured before training.")

    st.divider()
    st.subheader("Configuration")

    # ── Step 2: Target column ────────────────────────────────────────────────
    # Propose candidates: last column, columns named target/label/y, lowest-cardinality non-ID
    columns = [c["name"] for c in columns_info["columns"] if c["name"] not in parsed_excluded]

    # Auto-suggest target
    suggested_target = None
    lower_cols = {c.lower(): c for c in columns}
    for candidate in ["target", "label", "y", columns[-1] if columns else None]:
        if candidate and candidate in lower_cols:
            suggested_target = lower_cols[candidate]
            break
    if not suggested_target and columns:
        # Pick the lowest-cardinality non-numeric column (or last)
        non_id_cols = [c for c in columns if col_data.get(c, {}).get("n_unique", 99) > 1 and col_data.get(c, {}).get("unique_ratio", 1) < 0.9]
        if non_id_cols:
            suggested_target = min(non_id_cols, key=lambda c: col_data.get(c, {}).get("n_unique", 999))

    target_column = st.selectbox(
        "Target column",
        columns,
        index=columns.index(suggested_target) if suggested_target in columns else 0,
        help="The column you want to predict.",
    )

    # ── Step 3: Task type ────────────────────────────────────────────────────
    # Auto-suggest based on target dtype/cardinality
    target_info = col_data.get(target_column, {})
    target_unique = target_info.get("n_unique", 2)

    if target_info.get("is_numeric", False) and target_unique > 15:
        suggested_task = "regression"
        task_warning = f"Detected numeric target with {target_unique} unique values -> Regression"
    else:
        suggested_task = "classification"
        task_warning = f"Detected target with {target_unique} unique values -> Classification"

    task_type = st.radio(
        "Task type",
        ["classification", "regression"],
        index=0 if suggested_task == "classification" else 1,
        help=task_warning,
    )

    st.caption(task_warning)

    # ── Step 4: Primary metric ───────────────────────────────────────────────
    if task_type == "classification":
        metric_options = ["accuracy", "f1", "roc_auc", "precision", "recall"]
        metric_help = "F1 (macro) is a good default for imbalanced; ROC-AUC for probabilistic ranking."
        default_metric = "f1"
    else:
        metric_options = ["rmse", "mae", "r2"]
        metric_help = "RMSE penalizes large errors; MAE is more robust; R2 for explained variance."
        default_metric = "rmse"

    primary_metric = st.selectbox(
        "Primary metric",
        metric_options,
        index=metric_options.index(default_metric),
        help=metric_help,
    )

    # ── Step 5: Excluded columns ─────────────────────────────────────────────
    # Auto-flag likely ID/leakage columns
    exclude_candidates = []
    preview_rows = preview.get("rows") if preview else []
    n_rows = len(preview_rows) if preview_rows else 0
    for c in columns_info["columns"]:
        name = c["name"]
        if name == target_column:
            continue
        # Unique-per-row (ID column)
        if c.get("n_unique", 0) == n_rows and n_rows > 0:
            exclude_candidates.append(name)
        # free-text columns (object with high cardinality)
        elif c.get("is_categorical") and c.get("n_unique", 0) > 50:
            exclude_candidates.append(name)

    excluded = st.multiselect(
        "Exclude columns",
        [c["name"] for c in columns_info["columns"] if c["name"] != target_column],
        default=exclude_candidates,
        help="Select columns to exclude (IDs, leakage, free-text, etc.)",
    )

    # ── Step 6: Split strategy ───────────────────────────────────────────────
    # Auto-suggest
    has_datetime = any(c.get("is_datetime") for c in columns_info["columns"])

    split_options = ["random"]
    if task_type == "classification":
        split_options.append("stratified")
    if has_datetime:
        split_options.append("time_based")

    default_split = "stratified" if task_type == "classification" else "random"
    split_strategy = st.selectbox(
        "Split strategy",
        split_options,
        index=split_options.index(default_split) if default_split in split_options else 0,
        help="How to split train/test data.",
    )

    datetime_column = None
    if split_strategy == "time_based" and has_datetime:
        dt_cols = [c["name"] for c in columns_info["columns"] if c.get("is_datetime")]
        datetime_column = st.selectbox(
            "Date/time column for split",
            dt_cols,
            help="Rows will be sorted by this column before splitting.",
        )

    # ── Step 7: Notes ────────────────────────────────────────────────────────
    notes = st.text_area("Notes (optional)", value=ds.get("notes") or "", height=100)

    # ── Save ─────────────────────────────────────────────────────────────────
    if st.button("Save Configuration", type="primary", use_container_width=True):
        config = {
            "target_column": target_column,
            "task_type": task_type,
            "primary_metric": primary_metric,
            "excluded_columns": excluded,
            "split_strategy": split_strategy,
            "datetime_column": datetime_column,
            "notes": notes,
        }
        try:
            api.configure_dataset(dataset_id, config)
            st.success("Configuration saved! You can now start a training run.")
            st.rerun()
        except Exception as e:
            st.error(f"Failed to save: {e}")

    # ── Trigger training ─────────────────────────────────────────────────────
    st.divider()
    st.subheader("Training")

    col1, col2 = st.columns([3, 1])
    with col1:
        if is_configured or ds.get("target_column"):
            st.info(
                f"Ready to train!\n\n"
                f"Target: `{ds.get('target_column', target_column)}` | "
                f"Task: `{ds.get('task_type', task_type)}` | "
                f"Metric: `{ds.get('primary_metric', primary_metric)}`"
            )
        else:
            st.info("Save the configuration above before training.")
    with col2:
        if st.button("Start Training", type="primary", use_container_width=True,
                     disabled=not is_configured and not ds.get("target_column")):
            try:
                run = api.create_run(dataset_id, notes=notes)
                st.success(f"Training started! Run #{run['id']}")
                st.session_state.selected_run = run["id"]
                st.session_state["training_run_id"] = run["id"]
                st.rerun()
            except Exception as e:
                st.error(str(e))

    # Show training status if we have a run
    _show_training_status(api)


def _show_training_status(api):
    """Display training status with manual refresh (no blocking auto-polling)."""
    run_id = st.session_state.get("training_run_id")
    if not run_id:
        return

    # Check for finished runs that haven't been displayed yet
    status_data = api.get_run_status(run_id)
    status = status_data["status"]

    status_labels = {
        "queued": "QUEUED",
        "running": "RUNNING",
        "done": "DONE",
        "failed": "FAILED",
    }

    st.markdown(f"### Training Status: **{status_labels.get(status, status.upper())}**")

    status_placeholder = st.empty()

    if status == "queued":
        status_placeholder.info("Training is queued and will start shortly.")
        if st.button("Refresh Status", key="refresh_queued"):
            st.rerun()

    elif status == "running":
        status_placeholder.progress(0.5, text="Training in progress...")
        st.info("Training is running in the background. Click refresh to check progress.")
        # Show a refresh button instead of auto-polling
        if st.button("Refresh Status", key="refresh_running"):
            st.rerun()

    elif status == "done":
        status_placeholder.success(f"Training complete!")
        run = api.get_run(run_id)
        models = api.get_run_models(run_id)
        if models:
            st.dataframe(
                [
                    {
                        "Model": m["model_label"] or m["model_type"],
                        "Best": "Yes" if m["is_best"] else "",
                        "Metric Value": _get_metric_value(m, run),
                    }
                    for m in models
                ],
                use_container_width=True,
            )
        # Clear the run_id so we don't keep showing "done" forever
        if st.button("Dismiss", key="clear_done"):
            del st.session_state["training_run_id"]
            st.rerun()

    elif status == "failed":
        status_placeholder.error(f"Training failed: {status_data.get('error_message', 'Unknown error')}")
        if st.button("Dismiss", key="clear_failed"):
            del st.session_state["training_run_id"]
            st.rerun()


def _get_metric_value(model_dict, run):
    """Extract the primary metric value from a model's metrics dict."""
    metrics = model_dict.get("metrics") or {}
    metric_name = run.get("metric", "f1")
    val = metrics.get(metric_name)
    if val is not None:
        return round(val, 4)
    # Try alternate names
    for key in metrics:
        return round(metrics[key], 4) if isinstance(metrics[key], (int, float)) else str(metrics[key])[:30]
    return "N/A"
