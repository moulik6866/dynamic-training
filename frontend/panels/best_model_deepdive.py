"""Page 3 - Best Model Deep-dive: friendly evaluation with technical toggle.

Two-layer design:
  Layer 1 - "Model Report Card" with the headline metrics, a simple
    confusion-matrix visual (classification) or residual overview (regression),
    and the top features driving predictions.
  Layer 2 - full per-class metrics, hyperparameters, and raw numbers.
"""

import json
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import numpy as np

# ── Consistent palette ────────────────────────────────────────────────────────
PALETTE = {
    "primary": "#2E86AB",
    "secondary": "#A23B72",
    "accent": "#F18F01",
    "success": "#2ECC71",
    "danger": "#E74C3C",
    "neutral": "#95A5A6",
}
CAT_COLORS = px.colors.qualitative.Set2


def _caption(text: str):
    """Plain-language caption below a chart."""
    st.markdown(f"""<p style="font-size:0.9rem; color:#555; border-left:3px solid {PALETTE['primary']};
padding-left:12px; margin-top:-8px; margin-bottom:24px;">{text}</p>""",
                unsafe_allow_html=True)


def _metric_card(col, label, value, color=PALETTE["primary"], help_text=None):
    """Render a coloured metric card."""
    extra = f"<div style='font-size:0.75rem;color:#999;'>{help_text}</div>" if help_text else ""
    col.markdown(f"""<div style="background:#F8F9FA;border-radius:8px;
padding:12px 16px;border-left:4px solid {color};margin-bottom:8px;">
<div style="font-size:0.8rem;color:#666;">{label}</div>
<div style="font-size:1.6rem;font-weight:700;color:#222;">{value}</div>
{extra}
</div>""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  Main render
# ═══════════════════════════════════════════════════════════════════════════════

def render(api):
    st.title("Best Model Deep-dive")
    st.markdown("A closer look at the best-performing model - what it does well, "
                "where it struggles, and which features matter most.")

    runs = api.list_runs()
    if not runs:
        st.info("No training runs found.")
        return

    done_runs = [r for r in runs if r["status"] == "done"]
    if not done_runs:
        st.info("No completed runs yet.")
        return

    run_options = {
        f"Run #{r['id']} - {r['target_column']} ({r['created_at'][:10]})": r["id"]
        for r in done_runs
    }
    selected_label = st.selectbox("Select a completed run", list(run_options.keys()),
                                  key="deepdive_run")
    run_id = run_options[selected_label]
    st.session_state.selected_run = run_id

    run = api.get_run(run_id)
    models = api.get_run_models(run_id)
    best_models = [m for m in models if m.get("is_best")]

    if not best_models:
        st.warning("No best model identified for this run.")
        if models:
            st.write("Available models:", [m["model_type"] for m in models])
        return

    best = best_models[0]
    metrics_dict = best.get("metrics") or {}
    task_type = run.get("task_type", "classification")
    target_label = run.get("target_column", "Target")

    # ── Technical details toggle ────────────────────────────────────────────
    show_tech = st.checkbox("Show Technical Details",
                            help="Reveal per-class metrics, hyperparameters, "
                                 "and raw evaluation numbers.")

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  LAYER 1 - Summary (Model Report Card)
    # ═══════════════════════════════════════════════════════════════════════════

    # ── Section A: Headline Metrics ──────────────────────────────────────────
    st.subheader("Model Report Card")
    st.markdown(f"**Model:** {best.get('model_label', best['model_type'])}  |  "
                f"**Task:** {task_type.capitalize()}  |  "
                f"**Target:** `{target_label}`")

    metric_display = {
        "accuracy": ("Accuracy", "Overall correctness"),
        "f1": ("F1 Score", "Balance of precision and recall"),
        "roc_auc": ("ROC-AUC", "Ability to separate classes"),
        "precision": ("Precision", "Accuracy of positive predictions"),
        "recall": ("Recall", "Ability to find all positives"),
        "rmse": ("RMSE", "Average prediction error"),
        "mae": ("MAE", "Typical prediction error"),
        "r2": ("R2", "Variance explained by model"),
        "mse": ("MSE", "Squared prediction error"),
    }

    cols = st.columns(4)
    shown = 0
    for k, (label, help_text) in metric_display.items():
        if k in metrics_dict and metrics_dict[k] is not None and shown < 4:
            _metric_card(cols[shown], label,
                         round(metrics_dict[k], 4),
                         color=PALETTE["success"] if shown == 0 else PALETTE["primary"],
                         help_text=help_text)
            shown += 1

    st.divider()

    # ── Section B: Performance Visual (task-specific) ───────────────────────

    if task_type == "classification":
        st.subheader("How Often Is the Model Right?")

        cm = metrics_dict.get("confusion_matrix")
        run_metrics = run.get("metrics") or {}
        label_classes = (
            run_metrics.get("_label_classes")
            if isinstance(run_metrics, dict) else None
        )

        if cm:
            col_cm, col_desc = st.columns([3, 2])

            with col_cm:
                labels = (
                    label_classes if label_classes
                    else [f"Class {i}" for i in range(len(cm))]
                )
                # Make a readable confusion matrix with row & column labels
                cm_df = pd.DataFrame(
                    cm,
                    index=[f"Actual: {l}" for l in labels],
                    columns=[f"Predicted: {l}" for l in labels],
                )

                fig = px.imshow(
                    cm_df,
                    text_auto=True,
                    color_continuous_scale="Blues",
                    title=f"Confusion Matrix - {best.get('model_label', best['model_type'])}",
                    labels={"x": "What the Model Predicted", "y": "What Was Actually True"},
                    aspect="auto",
                )
                fig.update_layout(dragmode="pan", height=420)
                st.plotly_chart(fig, use_container_width=True)

            with col_desc:
                # Derive plain-language insight from the CM
                total = sum(sum(row) for row in cm)
                correct = sum(cm[i][i] for i in range(len(cm)))
                accuracy_pct = correct / total * 100 if total > 0 else 0

                st.markdown(f"**Overall accuracy:** {accuracy_pct:.1f}% "
                            f"({correct:,} of {total:,} test rows correct)")

                # Find which class is most confused
                if len(cm) >= 2:
                    misclassifications = []
                    for i in range(len(cm)):
                        for j in range(len(cm)):
                            if i != j and cm[i][j] > 0:
                                actual = labels[i] if labels else f"Class {i}"
                                predicted = labels[j] if labels else f"Class {j}"
                                misclassifications.append((cm[i][j], actual, predicted))
                    misclassifications.sort(reverse=True)

                    if misclassifications:
                        top_miss = misclassifications[0]
                        st.markdown(f"**Most common mistake:** The model predicted "
                                    f"**{top_miss[2]}** when it was actually **{top_miss[1]}** "
                                    f"({top_miss[0]} rows).")
                        if len(misclassifications) > 1:
                            second = misclassifications[1]
                            st.markdown(f"**Second most common:** Predicted "
                                        f"**{second[2]}** instead of **{second[1]}** "
                                        f"({second[0]} rows).")

                _caption("**How to read this chart:** The diagonal (darker) cells are "
                         "where the model got it right. Off-diagonal cells are mistakes. "
                         "A model with a strong diagonal is performing well.")

        # ── Per-class performance (simplified bar chart) ─────────────────────
        per_class = metrics_dict.get("per_class")
        if per_class:
            st.subheader("Performance by Group")
            st.markdown("Some groups may be easier to predict than others. "
                        "This chart shows the model's precision and recall for each group.")

            pc_data = []
            for cls, vals in per_class.items():
                cls_idx = int(cls)
                cls_label = (
                    label_classes[cls_idx] if label_classes and cls_idx < len(label_classes)
                    else str(cls)
                )
                pc_data.append({
                    target_label: cls_label,
                    "Precision": vals.get("precision", 0),
                    "Recall": vals.get("recall", 0),
                    "F1 Score": vals.get("f1", 0),
                })

            if pc_data:
                df_pc = pd.DataFrame(pc_data)
                fig = px.bar(
                    df_pc.melt(id_vars=target_label, var_name="Metric", value_name="Score"),
                    x=target_label, y="Score", color="Metric",
                    barmode="group",
                    title=f"How Well the Model Performs for Each {target_label} Group",
                    color_discrete_sequence=[PALETTE["primary"], PALETTE["secondary"], PALETTE["success"]],
                )
                fig.update_layout(dragmode="pan",
                                  yaxis_range=[0, 1],
                                  xaxis_title="",
                                  yaxis_title="Score")
                st.plotly_chart(fig, use_container_width=True)

                # Highlight weak groups
                weak_groups = []
                for row in pc_data:
                    if row["F1 Score"] < 0.5:
                        weak_groups.append(f"{row[target_label]} (F1 = {row['F1 Score']:.2f})")
                if weak_groups:
                    st.warning(f"The model struggles with: {', '.join(weak_groups)}. "
                               "These groups have few examples or are hard to distinguish.")
                else:
                    st.success("The model performs consistently across all groups.")

    # ──────────────────────────────────────────────────────────────────────────
    #  Regression case
    # ──────────────────────────────────────────────────────────────────────────
    if task_type == "regression":
        st.subheader("How Accurate Are the Predictions?")

        residuals = metrics_dict.get("residuals")
        y_true = metrics_dict.get("y_true_sample")
        y_pred = metrics_dict.get("y_pred_sample")

        if residuals:
            col1, col2 = st.columns(2)
            with col1:
                # Error distribution
                residuals_series = pd.Series(residuals)
                fig = px.histogram(
                    x=residuals, nbins=40,
                    title="How Big Are the Prediction Errors?",
                    labels={"x": "Error (Actual - Predicted)"},
                    color_discrete_sequence=[PALETTE["primary"]],
                    opacity=0.8,
                )
                fig.update_layout(dragmode="pan", bargap=0.05)
                fig.add_vline(x=0, line_dash="dash", line_color=PALETTE["danger"])
                st.plotly_chart(fig, use_container_width=True)

                mean_err = np.mean(residuals)
                std_err = np.std(residuals)
                _caption(f"Most errors fall between {mean_err - 2*std_err:.2f} and "
                         f"{mean_err + 2*std_err:.2f}. "
                         "The dashed line at zero = perfect prediction. "
                         "If the peak is centered on zero, the model is unbiased.")

            with col2:
                if y_pred and y_true and len(y_pred) == len(y_true):
                    fig = px.scatter(
                        x=y_true, y=y_pred,
                        title="Predicted vs Actual Values",
                        labels={"x": f"Actual {target_label}",
                                "y": f"Predicted {target_label}"},
                        opacity=0.6,
                        color_discrete_sequence=[PALETTE["primary"]],
                    )
                    fig.update_layout(dragmode="pan")
                    # Perfect-prediction line
                    min_v = min(min(y_true), min(y_pred))
                    max_v = max(max(y_true), max(y_pred))
                    fig.add_trace(go.Scatter(
                        x=[min_v, max_v], y=[min_v, max_v],
                        mode="lines", line=dict(dash="dash", color=PALETTE["danger"]),
                        name="Perfect Prediction",
                    ))
                    st.plotly_chart(fig, use_container_width=True)
                    _caption("Points close to the dashed diagonal = accurate predictions. "
                             "Points far from the line = the model's biggest mistakes. "
                             "If points scatter widely, the model may need improvement.")

    st.divider()

    # ── Section C: Feature Importance ────────────────────────────────────────
    st.subheader("Which Features Drive Predictions?")
    st.markdown("These are the columns that have the strongest influence on what "
                "the model predicts. Longer bars = more important.")

    try:
        fi_data = api.get_feature_importance(run_id)
        feature_importance = fi_data.get("feature_importance")
    except Exception:
        feature_importance = None

    if feature_importance:
        fi_items = sorted(feature_importance.items(),
                          key=lambda x: abs(x[1]), reverse=True)
        fi_df = pd.DataFrame(fi_items, columns=["Feature", "Importance"])
        fi_df["Abs Importance"] = fi_df["Importance"].abs()

        top_n = min(20, len(fi_df))
        # Sort ascending for horizontal bar (top at top)
        plot_df = fi_df.head(top_n).sort_values("Importance", ascending=True)

        fig = px.bar(
            plot_df,
            x="Importance", y="Feature",
            orientation="h",
            title=f"Top {top_n} Features - What Matters Most",
            color="Importance",
            color_continuous_scale="RdBu_r",
            text_auto=".3f",
            labels={"Importance": "Influence on Predictions", "Feature": ""},
        )
        fig.update_layout(dragmode="pan",
                          yaxis={"categoryorder": "total ascending"},
                          height=35 * top_n + 80,
                          xaxis_title="Influence on Predictions")
        fig.update_traces(textposition="outside")
        st.plotly_chart(fig, use_container_width=True)

        # Plain-language insight
        top3 = fi_df.head(3)
        parts = [f"**{r['Feature']}** (score: {r['Importance']:+.3f})"
                 for _, r in top3.iterrows()]
        st.success(f"**Top 3 most influential features:** " + ", ".join(parts) + ".")
        _caption("These are the columns the model relies on most. If any of these "
                 "are surprising or hard to measure, it's worth investigating further. "
                 "Features near zero have little impact and could potentially be dropped "
                 "in future runs.")

        # Show bottom (least important) features too
        bottom_n = min(5, len(fi_df))
        if bottom_n > 0 and len(fi_df) > 3:
            bottom_df = fi_df.tail(bottom_n)
            low_parts = [f"`{r['Feature']}` ({r['Importance']:.3f})"
                         for _, r in bottom_df.iterrows()]
            st.caption(f"**Least influential:** {', '.join(low_parts)} - "
                       "these contribute very little to predictions.")
    else:
        st.info("No feature importance available for this model type.")

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  LAYER 2 - Technical Details (toggle only)
    # ═══════════════════════════════════════════════════════════════════════════
    if show_tech:
        st.subheader("Technical Details")

        # ── Per-class raw table ──────────────────────────────────────────────
        if task_type == "classification" and per_class:
            st.markdown("**Per-Class Metrics - Raw Values**")
            pc_raw = []
            for cls, vals in per_class.items():
                cls_idx = int(cls)
                cls_label = (
                    label_classes[cls_idx] if label_classes and cls_idx < len(label_classes)
                    else str(cls)
                )
                row = {target_label: cls_label}
                row.update({k: round(v, 4) if isinstance(v, float) else v
                            for k, v in vals.items()})
                pc_raw.append(row)
            if pc_raw:
                st.dataframe(pd.DataFrame(pc_raw), use_container_width=True, hide_index=True)

        # ── Residual scatter vs predicted (regression) ───────────────────────
        if task_type == "regression" and residuals and y_pred:
            st.markdown("**Residuals vs Predicted Values**")
            fig = px.scatter(
                x=y_pred[:len(residuals)],
                y=residuals,
                title="Residuals vs Predicted (heteroscedasticity check)",
                labels={"x": "Predicted Value", "y": "Residual (Actual - Predicted)"},
                opacity=0.5,
                color_discrete_sequence=[PALETTE["secondary"]],
            )
            fig.update_layout(dragmode="pan")
            fig.add_hline(y=0, line_dash="dash", line_color=PALETTE["danger"])
            st.plotly_chart(fig, use_container_width=True)
            _caption("If the dots spread out like a fan (wider at one end), "
                     "the model's error grows with the value - this is called "
                     "heteroscedasticity and may need attention.")

        # ── Feature importance raw table ─────────────────────────────────────
        if feature_importance is not None:
            st.markdown("**Feature Importance - All Features**")
            st.dataframe(fi_df, use_container_width=True, hide_index=True)

        # ── Hyperparameters ──────────────────────────────────────────────────
        st.markdown("**Hyperparameters**")
        hp = best.get("hyperparameters") or {}
        if hp:
            hp_df = pd.DataFrame(list(hp.items()),
                                 columns=["Parameter", "Value"])
            st.dataframe(hp_df, use_container_width=True, hide_index=True)

            # Show number of tuned parameters
            st.caption(f"**{len(hp)} hyperparameters** were tuned via Optuna "
                       f"to find the best configuration.")
        else:
            st.info("No hyperparameters stored.")

        # ── Model metadata ───────────────────────────────────────────────────
        st.markdown("**Model Metadata**")
        meta_df = pd.DataFrame([
            ("Model Type", best.get("model_type", "-")),
            ("Model Label", best.get("model_label", "-")),
            ("Is Baseline", "Yes" if best.get("is_baseline") else "No"),
            ("Is Best", "Yes" if best.get("is_best") else "No"),
            ("Created", best.get("created_at", "-")),
        ], columns=["Property", "Value"])
        st.dataframe(meta_df, use_container_width=True, hide_index=True)

    # ═══════════════════════════════════════════════════════════════════════════
    #  Run Notes (RAG) — always visible
    # ═══════════════════════════════════════════════════════════════════════════
    st.divider()
    st.subheader("📝 Experiment Notes")
    st.markdown(
        "Record what you learned from this training run. These notes are embedded "
        "and retrievable by the AI assistant when you ask questions about your models. "
        "For example: *'Capping outliers at 99th percentile improved accuracy by 2%.'*"
    )

    # ── Add a new note ──────────────────────────────────────────────────────
    with st.form("run_note_form", clear_on_submit=True):
        new_note = st.text_area(
            "New note",
            placeholder="What did you learn from this run?",
            key=f"run_note_input_{run_id}",
        )
        if st.form_submit_button("💾 Save Note", use_container_width=True):
            if new_note.strip():
                try:
                    api.add_run_note(run_id, new_note.strip())
                    st.success("Note saved! It will be available to the AI assistant.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to save note: {e}")
            else:
                st.warning("Please enter a note.")

    # ── Display existing notes ──────────────────────────────────────────────
    try:
        notes = api.get_run_notes(run_id)
    except Exception:
        notes = []

    if notes:
        st.markdown(f"**{len(notes)} note(s) for this run:**")
        for note in notes:
            with st.container():
                col1, col2 = st.columns([5, 1])
                with col1:
                    st.markdown(
                        f"<div style='background:#F8F9FA;border-radius:8px;"
                        f"padding:10px 14px;border-left:4px solid {PALETTE['primary']};"
                        f"margin:4px 0;font-size:0.9rem;color:#333;'>"
                        f"{note['content']}</div>",
                        unsafe_allow_html=True,
                    )
                    if note.get("created_at"):
                        st.caption(f"Added: {note['created_at'][:16]}")
                with col2:
                    if st.button("🗑️", key=f"del_note_{note['id']}",
                                 help="Delete this note"):
                        try:
                            api.delete_run_note(note["id"])
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed to delete: {e}")
    else:
        st.info("No notes yet. Add your first experiment note above!")
