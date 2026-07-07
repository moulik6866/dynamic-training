"""Page 2 - Model Comparison: baseline vs candidates vs tuned.

Two-layer design:
  Layer 1 - friendly comparison chart + "Winner" card + plain-language takeaways.
  Layer 2 - full metrics table and hyperparameters for advanced users.
"""

import json
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Consistent palette ────────────────────────────────────────────────────────
PALETTE = {
    "primary": "#2E86AB",
    "secondary": "#A23B72",
    "accent": "#F18F01",
    "success": "#2ECC71",
    "danger": "#E74C3C",
    "neutral": "#95A5A6",
}
STATUS_COLORS = {
    "Best": PALETTE["success"],
    "Baseline": PALETTE["neutral"],
    "Candidate": PALETTE["primary"],
}


def _caption(text: str):
    """Plain-language caption below a chart."""
    st.markdown(f"""<p style="font-size:0.9rem; color:#555; border-left:3px solid {PALETTE['primary']};
padding-left:12px; margin-top:-8px; margin-bottom:24px;">{text}</p>""",
                unsafe_allow_html=True)


def _metric_card(col, label, value, color=PALETTE["primary"]):
    """Render a coloured metric card."""
    col.markdown(f"""<div style="background:#F8F9FA;border-radius:8px;
padding:12px 16px;border-left:4px solid {color};margin-bottom:8px;">
<div style="font-size:0.8rem;color:#666;">{label}</div>
<div style="font-size:1.6rem;font-weight:700;color:#222;">{value}</div>
</div>""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  Main render
# ═══════════════════════════════════════════════════════════════════════════════

def render(api):
    st.title("Model Comparison")
    st.markdown("See how different models performed side-by-side, and find out "
                "which one is the best choice for your data.")

    runs = api.list_runs()
    if not runs:
        st.info("No training runs found. Start training in Phase 0.")
        return

    # ── Run selector ─────────────────────────────────────────────────────────
    run_options = {
        f"Run #{r['id']} ({r['status']}) - {r['target_column']} ({r['created_at'][:10]})": r["id"]
        for r in runs
    }
    selected_label = st.selectbox("Select a training run", list(run_options.keys()),
                                  key="comp_run_sel")
    run_id = run_options[selected_label]
    st.session_state.selected_run = run_id

    run = api.get_run(run_id)
    if run["status"] != "done":
        st.warning(f"Run status is '{run['status']}'. Please wait for it to complete.")
        if run["status"] == "running":
            status_data = api.get_run_status(run_id)
            st.info(f"Status: {status_data.get('status', 'running')}")
        return

    models = api.get_run_models(run_id)
    if not models:
        st.warning("No models found for this run.")
        return

    metric = run.get("metric", "f1")
    higher_is_better = metric in ("accuracy", "f1", "roc_auc", "precision", "recall", "r2")
    metric_label = metric.upper()

    # ── Build comparison data ────────────────────────────────────────────────
    table_data = []
    for m in models:
        metrics_dict = m.get("metrics") or {}
        metric_val = metrics_dict.get(metric, None)
        if metric_val is None:
            # Fallback: find any scalar metric
            for k, v in metrics_dict.items():
                if isinstance(v, (int, float)) and k not in (
                    "confusion_matrix", "residuals", "per_class",
                    "y_true_sample", "y_pred_sample"
                ):
                    metric_val = v
                    break

        table_data.append({
            "Model": m["model_label"] or m["model_type"],
            "Type": m["model_type"],
            "is_best": m["is_best"],
            "is_baseline": m["is_baseline"],
            metric_label: round(metric_val, 4) if metric_val is not None else "N/A",
            "Status": ("Best" if m["is_best"]
                       else "Baseline" if m["is_baseline"]
                       else "Candidate"),
        })

    df_compare = pd.DataFrame(table_data)
    df_plot = df_compare[df_compare[metric_label] != "N/A"].copy()
    df_plot[metric_label] = pd.to_numeric(df_plot[metric_label], errors="coerce")

    # ═══════════════════════════════════════════════════════════════════════════
    #  LAYER 1 - Summary (always shown)
    # ═══════════════════════════════════════════════════════════════════════════

    # ── Winner card ──────────────────────────────────────────────────────────
    best_row = df_compare[df_compare["is_best"]]
    baseline_row = df_compare[df_compare["is_baseline"]]

    st.subheader("Best Model")

    if not best_row.empty:
        best = best_row.iloc[0]
        bval = best.get(metric_label, "N/A")

        col1, col2, col3, col4 = st.columns(4)
        _metric_card(col1, "Best Model", best["Model"], color=PALETTE["success"])
        _metric_card(col2, f"{metric_label} Score",
                     f"{bval:.4f}" if isinstance(bval, float) else str(bval),
                     color=PALETTE["success"])

        # Improvement over baseline
        if not baseline_row.empty:
            bl = baseline_row.iloc[0]
            bl_val = bl.get(metric_label, "N/A")
            if isinstance(bval, float) and isinstance(bl_val, float):
                diff = bval - bl_val
                direction = "better" if (higher_is_better and diff > 0) or (not higher_is_better and diff < 0) else "worse"
                arrow = "^" if diff > 0 else "v"
                color = PALETTE["success"] if direction == "better" else PALETTE["danger"]
                _metric_card(col3, f"vs Baseline ({bl['Model']})",
                             f"{arrow} {abs(diff):.4f}",
                             color=color)
                _metric_card(col4, "Improvement?",
                             "Yes" if direction == "better" else "No",
                             color=color)

                # Plain-language insight
                if direction == "better":
                    st.success(f"**{best['Model']}** outperforms the baseline "
                               f"(+{abs(diff):.4f}) - the extra complexity is paying off.")
                else:
                    st.warning(f"**{best['Model']}** did not beat the baseline "
                               f"({diff:+.4f}). The simple baseline may be sufficient.")
        else:
            _metric_card(col3, metric_label, f"{bval:.4f}" if isinstance(bval, float) else str(bval))

    # ── Comparison bar chart ────────────────────────────────────────────────
    st.subheader(f"{metric_label} - How Models Compare")

    if not df_plot.empty:
        fig = px.bar(
            df_plot,
            x="Model", y=metric_label,
            color="Status",
            color_discrete_map=STATUS_COLORS,
            title=f"{metric_label} by Model",
            text_auto=".4f",
        )
        fig.update_layout(
            dragmode="pan",
            xaxis_tickangle=-25,
            showlegend=True,
            yaxis_title=metric_label,
            xaxis_title="",
            bargap=0.35,
        )
        fig.update_traces(textposition="outside")
        st.plotly_chart(fig, use_container_width=True)

        # Determine metric direction wording
        dir_text = "higher is better" if higher_is_better else "lower is better"
        best_name = best["Model"] if not best_row.empty else "the tuned model"
        _caption(f"**{best_name}** leads on {metric_label}. "
                 f"Remember: {dir_text} for this metric. "
                 "The baseline (gray) shows the minimum performance we'd get from a simple guess.")

    # ── Save buttons ─────────────────────────────────────────────────────────
    st.subheader("Save Models for Quick Predict")
    st.caption("Saved models appear in the 'Saved Models' page - predict without "
               "going through a run.")

    save_cols = st.columns(len(models))
    for idx, m in enumerate(models):
        with save_cols[idx]:
            model_id = m["id"]
            is_saved = m.get("is_user_saved", False)
            btn_label = "Saved" if is_saved else "Save"
            if st.button(
                btn_label,
                key=f"save_model_comp_{model_id}",
                use_container_width=True,
                type="secondary" if not is_saved else "primary",
            ):
                try:
                    api.save_model(model_id)
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed: {e}")

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  LAYER 2 - Technical Details (toggle)
    # ═══════════════════════════════════════════════════════════════════════════
    show_tech = st.checkbox("Show Technical Details",
                            help="View all metrics, hyperparameters, and raw scores "
                                 "for every model.")

    if show_tech:
        # ── All models - full metrics table ──────────────────────────────────
        st.markdown("**All Models - Full Metrics**")
        all_metrics = []
        for m in models:
            metrics_dict = m.get("metrics") or {}
            row = {"Model": m["model_label"] or m["model_type"]}
            skip_keys = {"confusion_matrix", "residuals", "per_class",
                         "y_true_sample", "y_pred_sample"}
            for k, v in metrics_dict.items():
                if k in skip_keys or not isinstance(v, (int, float)):
                    continue
                row[k] = round(v, 4) if isinstance(v, float) else v
            all_metrics.append(row)

        if all_metrics:
            st.dataframe(pd.DataFrame(all_metrics), use_container_width=True, hide_index=True)

        # ── Comparison by multiple metrics ────────────────────────────────────
        if len(all_metrics) >= 2:
            df_multi = pd.DataFrame(all_metrics).set_index("Model")
            metric_cols = [c for c in df_multi.columns if c != "Model"]
            if len(metric_cols) >= 2:
                st.markdown("**Multi-Metric Comparison**")
                fig = px.bar(
                    df_multi.reset_index().melt(id_vars="Model",
                                                value_vars=metric_cols,
                                                var_name="Metric", value_name="Score"),
                    x="Model", y="Score", color="Metric",
                    barmode="group",
                    title="All Metrics Across Models",
                )
                fig.update_layout(dragmode="pan", xaxis_tickangle=-25)
                st.plotly_chart(fig, use_container_width=True)
                _caption("Each group of bars shows a different evaluation metric. "
                         "The best model may vary depending on which metric matters most "
                         "for your business goal.")

        # ── Hyperparameters ──────────────────────────────────────────────────
        st.markdown("**Model Hyperparameters**")
        hp_tabs = st.tabs([m.get("model_label", m["model_type"]) for m in models])
        for idx, m in enumerate(models):
            with hp_tabs[idx]:
                hp = m.get("hyperparameters") or {}
                if hp:
                    hp_df = pd.DataFrame(list(hp.items()),
                                         columns=["Parameter", "Value"])
                    st.dataframe(hp_df, use_container_width=True, hide_index=True)
                else:
                    st.info("No hyperparameters stored.")

    # ── Bottom summary insight ───────────────────────────────────────────────
    st.divider()
    st.subheader("Summary")

    if not best_row.empty and not baseline_row.empty:
        best_val = best_row.iloc[0].get(metric_label, "N/A")
        bl_val = baseline_row.iloc[0].get(metric_label, "N/A")
        if isinstance(best_val, float) and isinstance(bl_val, float):
            diff = best_val - bl_val
            direction = "improvement" if (higher_is_better and diff > 0) or (not higher_is_better and diff < 0) else "regression"
            pct = (abs(diff) / bl_val * 100) if bl_val != 0 else 0

            st.markdown(f"""
- **Winner:** {best_row.iloc[0]['Model']} ({metric_label} = **{best_val:.4f}**)
- **Baseline:** {baseline_row.iloc[0]['Model']} ({metric_label} = **{bl_val:.4f}**)
- **Difference:** {diff:+.4f} ({pct:.1f}% {direction})
""")
            if direction == "improvement":
                st.success("The tuned model provides a meaningful improvement "
                           "over a simple baseline - training was worthwhile.")
            else:
                st.info("The baseline performed best - sometimes simple is better. "
                        "Consider using the baseline model for predictions.")
