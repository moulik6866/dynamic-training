"""Page 1 - Data Overview: 6-section EDA with plain-English explanations.

Structure:
  1. Dataset Overview - orientation: rows, cols, column descriptions, health snapshot
  2. Individual Feature Analysis - numeric distributions, categorical frequencies, target focus
  3. Relationships Between Features - correlation with target, cross-tabs
  4. Data Quality Issues - missing values, outliers, duplicates
  5. Feature Importance / Signal Strength - pre-training preview
  6. Train-Ready Summary - action plan connecting analysis to ML pipeline
"""

import json
import os
import tempfile
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── Consistent palette ────────────────────────────────────────────────────────
PALETTE = {
    "primary": "#2E86AB",
    "secondary": "#A23B72",
    "accent": "#F18F01",
    "success": "#2ECC71",
    "danger": "#E74C3C",
    "neutral": "#95A5A6",
    "bg_light": "#F8F9FA",
}
CAT_COLORS = px.colors.qualitative.Set2
CONTINUOUS_POS = "Tealgrn"


def _caption(text: str):
    st.markdown(f"""<p style="font-size:0.9rem; color:#555; border-left:3px solid {PALETTE['primary']};
padding-left:12px; margin-top:-8px; margin-bottom:24px;">{text}</p>""",
                unsafe_allow_html=True)


def _metric_card(col, label, value, help_text=None):
    tile_html = f"""<div style="background:{PALETTE['bg_light']};border-radius:8px;
padding:12px 16px;border-left:4px solid {PALETTE['primary']};margin-bottom:8px;">
<div style="font-size:0.8rem;color:#666;">{label}</div>
<div style="font-size:1.6rem;font-weight:700;color:#222;">{value}</div>
</div>"""
    if help_text:
        tile_html = tile_html.replace("</div>", f"<div style='font-size:0.75rem;color:#999;'>{help_text}</div></div>")
    col.markdown(tile_html, unsafe_allow_html=True)


def _safe_top_value(info):
    tv = info.get("top_values", {})
    if not tv:
        return "N/A", 0
    first = list(tv.values())[0]
    if isinstance(first, dict):
        return list(tv.keys())[0], first.get("pct", 0)
    return list(tv.keys())[0], 0


def _outlier_summary(info):
    if info.get("outlier_count") is not None:
        return (info["outlier_count"], info["outlier_pct"],
                info.get("lower_fence"), info.get("upper_fence"))
    return None


def _llm_explain(api, cache_key, chart_type, chart_title, data_summary):
    session_key = f"llm_explain_{cache_key}"
    if session_key not in st.session_state:
        try:
            resp = api.explain_graph(chart_type, chart_title, data_summary)
            st.session_state[session_key] = resp.get("explanation", "")
        except Exception:
            st.session_state[session_key] = ""
    explanation = st.session_state.get(session_key, "")
    if explanation:
        st.markdown(
            f"""<div style="background:#F0F7FF;border-radius:8px;padding:10px 14px;
border-left:4px solid {PALETTE['primary']};margin:4px 0 16px 0;font-size:0.9rem;color:#333;">
{explanation}</div>""",
            unsafe_allow_html=True,
        )
    else:
        st.caption("_AI explanation not available (LLM_API_KEY not set)._")


def _skew_explanation(skew):
    """Return a plain-English explanation of skew."""
    if skew is None:
        return ""
    if abs(skew) < 0.5:
        return "Values are fairly evenly spread around the middle -- no skew concern."
    if skew > 1:
        return (f"Values are bunched at the low end (skew = {skew:.2f}). "
                "This can confuse some models that expect a balanced spread. "
                "The pipeline may apply a log transform to help.")
    if skew < -1:
        return (f"Values are bunched at the high end (skew = {skew:.2f}). "
                "This can confuse some models that expect a balanced spread. "
                "The pipeline may apply a log transform to help.")
    return f"Mild skew ({skew:.2f}) -- generally acceptable for most models."


# ═══════════════════════════════════════════════════════════════════════════════
#  Main render
# ═══════════════════════════════════════════════════════════════════════════════

def render(api):
    st.title("Data Overview")
    st.markdown("A complete tour of your dataset -- what each column means, "
                "what's healthy, what needs attention, and how it all feeds "
                "into the model.")

    # ── Dataset selector + upload (in the same dropdown) ─────────────────────
    datasets = api.list_datasets()
    _UPLOAD_SENTINEL = "__upload_new_dataset__"

    ds_options = {d["filename"]: d["id"] for d in datasets}
    ds_options["+ Upload new dataset"] = _UPLOAD_SENTINEL

    selected_label = st.selectbox("Select dataset", list(ds_options.keys()), key="data_overview_ds_sel")
    selected_val = ds_options[selected_label]

    # If user picked the upload sentinel, show the uploader
    if selected_val == _UPLOAD_SENTINEL:
        st.info("Choose a file to upload as a new dataset.")
        uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx", "xls"],
                                     key="data_overview_upload")
        if uploaded:
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded.name)[1]) as tmp:
                tmp.write(uploaded.getvalue())
                tmp_path = tmp.name
            try:
                ds = api.upload_dataset(tmp_path)
                st.success(f"Uploaded: {uploaded.name}")
                st.rerun()
            except Exception as e:
                st.error(str(e))
            finally:
                os.unlink(tmp_path)
        st.stop()

    dataset_id = selected_val

    ds = api.get_dataset(dataset_id)
    profile = ds.get("profile")
    if not profile:
        st.warning("No profile data available. Re-upload the dataset.")
        return

    target_col = ds.get("target_column")
    numeric_cols = profile.get("numeric_columns", [])
    cat_cols = profile.get("categorical_columns", [])
    dt_cols = profile.get("datetime_columns", [])
    text_cols = profile.get("text_columns", [])
    num_rows = profile.get("num_rows", "?")
    num_cols = profile.get("num_columns", "?")

    def _load_data(n=1000):
        try:
            preview = api.preview_dataset(dataset_id, n=min(n, 1000))
            if preview and preview.get("rows"):
                return pd.DataFrame(preview["rows"])
        except Exception:
            return None
        return None

    df_preview = _load_data(1000)

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 1 - Dataset Overview (orientation)
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("1. Dataset Overview")
    st.markdown("A bird's-eye view of what we're working with.")

    # Rows / cols metric cards
    row1 = st.columns(5)
    _metric_card(row1[0], "Total Rows",
                 f"{num_rows:,}" if isinstance(num_rows, int) else str(num_rows),
                 "Records in the dataset")
    _metric_card(row1[1], "Total Columns", num_cols, "Features + target")
    _metric_card(row1[2], "Numeric", len(numeric_cols), "Measured as numbers")
    _metric_card(row1[3], "Categorical", len(cat_cols), "Grouped as labels")
    _metric_card(row1[4], "Text / Date", len(text_cols) + len(dt_cols),
                 "Free-text or time-based")

    # Plain-English column table
    col_info_data = []
    for cname, info in profile.get("columns", {}).items():
        dtype = info.get("dtype", "?")
        kind = "Numeric" if info.get("is_numeric") else "Categorical" if info.get("is_categorical") else "Datetime" if info.get("is_datetime") else "Text"
        # Plain English description
        if kind == "Numeric":
            desc = f"Measured number, ranges from {info.get('min', '?'):.2f} to {info.get('max', '?'):.2f}"
        elif kind == "Categorical":
            n_u = info.get("n_unique", "?")
            top, _ = _safe_top_value(info)
            desc = f"Category with {n_u} different labels, most common: {top}"
        elif kind == "Datetime":
            desc = "Date or time value"
        else:
            desc = "Free-form text"
        npct = info.get("null_pct", 0)
        col_info_data.append({
            "Column": cname,
            "Type": kind,
            "What It Contains": desc,
            "Missing": f"{npct:.1f}%" if npct > 0 else "None",
        })

    if col_info_data:
        st.dataframe(pd.DataFrame(col_info_data), use_container_width=True, hide_index=True)
        _caption("Each column is listed with its data type in plain English "
                 "and how many values are missing.")

    # Quick health snapshot
    dup_info = profile.get("duplicate_rows", {})
    dup_count = dup_info.get("count", 0)
    dup_pct = dup_info.get("pct", 0)

    cols_with_missing = sum(
        1 for info in profile.get("columns", {}).values() if info.get("null_pct", 0) > 0
    )
    total_missing_cells = sum(
        info.get("null_count", 0) for info in profile.get("columns", {}).values()
    )

    health_items = []
    if total_missing_cells == 0 and dup_count == 0:
        st.success("Health check: Your data is fully clean -- no missing values, no duplicates.")
    else:
        if total_missing_cells > 0:
            health_items.append(f"**{total_missing_cells:,}** empty cells across **{cols_with_missing}** column(s)")
        if dup_count > 0:
            health_items.append(f"**{dup_count:,}** duplicate rows ({dup_pct:.1f}%)")
        st.info("Health snapshot: " + " | ".join(health_items))

    if target_col:
        st.info(f"Target column: **{target_col}** -- this is what the model will learn to predict.")

    # ── Column Descriptions (RAG) ─────────────────────────────────────────────
    with st.expander("📝 Column Descriptions (enhance AI understanding)", expanded=False):
        st.markdown(
            "Add plain-English descriptions for each column. These are stored as "
            "embeddings and retrieved by the AI when you ask questions about this "
            "dataset. For example: *'Salary - annual base salary in USD, before taxes'*."
        )

        try:
            existing_descriptions = api.get_column_descriptions(dataset_id)
            desc_map = {d["column_name"]: d["description"] for d in existing_descriptions}
        except Exception:
            desc_map = {}

        # Show description editor for each column
        cols_in_profile = list(profile.get("columns", {}).keys())
        if cols_in_profile:
            # Use a form to batch-save
            with st.form("column_descriptions_form"):
                updated_descs = {}
                for col_name in cols_in_profile:
                    current = desc_map.get(col_name, "")
                    new_desc = st.text_input(
                        f"**{col_name}** ({profile['columns'][col_name].get('dtype', '?')})",
                        value=current,
                        placeholder="Describe what this column means...",
                        key=f"col_desc_{dataset_id}_{col_name}",
                    )
                    if new_desc.strip():
                        updated_descs[col_name] = new_desc.strip()

                if st.form_submit_button("💾 Save Column Descriptions", use_container_width=True):
                    saved = 0
                    errors = 0
                    for col_name, desc in updated_descs.items():
                        try:
                            api.set_column_description(dataset_id, col_name, desc)
                            saved += 1
                        except Exception:
                            errors += 1
                    if saved > 0:
                        st.success(f"Saved {saved} column description(s).")
                    if errors > 0:
                        st.error(f"Failed to save {errors} description(s). "
                                 "Check that OPENAI_API_KEY is set on the backend.")
        else:
            st.info("No columns found in profile data.")

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 2 - Individual Feature Analysis
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("2. Individual Feature Analysis")
    st.markdown("A closer look at each column -- how values are distributed "
                "and what that means for the model.")

    # ── 2a. Numeric columns ─────────────────────────────────────────────────
    if numeric_cols:
        st.markdown("**Numeric Columns -- Distribution & Spread**")
        st.markdown("These are measured numbers. The chart below shows the "
                    "range, typical values, and any unusual extremes.")

        if df_preview is not None:
            box_cols = numeric_cols[:min(10, len(numeric_cols))]
            if box_cols:
                fig = go.Figure()
                for idx, col in enumerate(box_cols):
                    if col in df_preview.columns:
                        clean = df_preview[col].dropna()
                        if len(clean) > 0:
                            fig.add_trace(go.Box(
                                y=clean, name=col,
                                fillcolor=CAT_COLORS[idx % len(CAT_COLORS)],
                                marker_color=CAT_COLORS[idx % len(CAT_COLORS)],
                                line_color=CAT_COLORS[idx % len(CAT_COLORS)],
                                boxmean="sd",
                                boxpoints="suspectedoutliers",
                                line_width=1.5, opacity=0.85,
                            ))
                fig.update_layout(
                    height=380,
                    title="Value Spread by Column",
                    dragmode="pan", yaxis_title="Value",
                )
                st.plotly_chart(fig, use_container_width=True)
                _caption("**How to read:** The coloured box shows where the middle 50% of values sit. "
                         "The line inside is the average. Dots far from the box are unusual values "
                         "that might need attention.")

            # Per-column stats + skew explanation
            for col in numeric_cols[:8]:
                info = profile.get("columns", {}).get(col, {})
                if info.get("is_numeric"):
                    col_a, col_b = st.columns([2, 1])
                    with col_a:
                        st.markdown(f"**{col}** -- {info.get('mean', '?'):.2f} average, "
                                    f"ranges from {info.get('min', '?'):.2f} to {info.get('max', '?'):.2f}, "
                                    f"typical: {info.get('q1', 0):.2f} - {info.get('q3', 0):.2f}")
                        skew = info.get("skewness")
                        if skew is not None:
                            st.caption(_skew_explanation(skew))
                    with col_b:
                        st.metric("Median", f"{info.get('median', '?'):.2f}" if info.get('median') else "?")
                        st.caption("Middle value (half above, half below)")

        _caption("**Why skew matters:** If values are bunched at one end, the model sees mostly "
                 "similar numbers and may struggle with extreme ones. The pipeline can apply "
                 "transformations to spread them out more evenly.")

    # ── 2b. Categorical columns ─────────────────────────────────────────────
    if cat_cols:
        non_target_cat = [c for c in cat_cols if c != target_col]
        if non_target_cat:
            st.markdown("**Categorical Columns -- Frequency & Balance**")
            st.markdown("These columns contain groups or labels. Large imbalances "
                        "mean the model may have trouble learning rare categories.")

            # Pre-compute cardinality data
            high_card_cols = []
            for col in non_target_cat:
                info = profile.get("columns", {}).get(col, {})
                n_unique = info.get("n_unique", "?")
                if isinstance(n_unique, int) and n_unique > 20:
                    high_card_cols.append(col)

            if df_preview is not None:
                cat_to_show = [c for c in non_target_cat if c not in high_card_cols][:4]
                n_cat = len(cat_to_show)
                if n_cat > 0:
                    fig = make_subplots(
                        rows=n_cat, cols=1,
                        subplot_titles=cat_to_show,
                        vertical_spacing=0.15,
                    )
                    for idx, col in enumerate(cat_to_show):
                        if col in df_preview.columns:
                            vc = df_preview[col].value_counts().head(12)
                            fig.add_trace(
                                go.Bar(x=vc.values, y=[str(k) for k in vc.index],
                                       orientation="h", name=col,
                                       marker_color=CAT_COLORS[idx % len(CAT_COLORS)],
                                       text=vc.values, textposition="outside"),
                                row=idx + 1, col=1,
                            )
                    fig.update_layout(
                        height=180 * n_cat + 40,
                        title="How Rows Are Distributed Across Categories",
                        showlegend=False, dragmode="pan",
                    )
                    fig.update_xaxes(title_text="Number of Rows")
                    st.plotly_chart(fig, use_container_width=True)

                    _llm_explain(api, f"cat_columns_{dataset_id}", "bar_chart",
                                 "Categorical Column Distributions",
                                 {"columns_shown": cat_to_show,
                                  "high_cardinality_columns": high_card_cols})

                    _caption("Longer bars = more rows in that category. If one bar dominates, "
                             "the model will see mostly that value and may struggle with the rarer ones.")

            # Cardinality flag
            if high_card_cols:
                st.warning(f"**Columns with many unique values:** {', '.join(high_card_cols)}. "
                           "These have more than 20 different labels, which may need "
                           "special encoding during training.")

    # ── 2c. Target column (most important) ──────────────────────────────────
    if target_col and target_col in profile.get("columns", {}):
        st.markdown("**Target Column -- The Most Important Column**")
        st.markdown("This is **what the model will try to predict**. "
                    "If it's imbalanced, the model can be biased toward the majority group.")

        target_info = profile["columns"][target_col]

        if target_info.get("is_numeric"):
            # Regression target
            if df_preview is not None and target_col in df_preview.columns:
                col_chart, col_stats = st.columns([3, 1])
                with col_chart:
                    fig = px.histogram(
                        df_preview, x=target_col, nbins=40,
                        title=f"How {target_col} Values Are Spread",
                        opacity=0.8,
                        color_discrete_sequence=[PALETTE["primary"]],
                        labels={target_col: target_col, "count": "Number of Rows"},
                    )
                    fig.update_layout(dragmode="pan", bargap=0.05)
                    fig.add_vline(x=target_info.get("mean", 0),
                                  line_dash="dash", line_color=PALETTE["danger"],
                                  annotation_text=f"Mean: {target_info.get('mean', 0):.1f}")
                    st.plotly_chart(fig, use_container_width=True)

                    t = target_info
                    st.markdown(f"Range: **{t.get('min', '?'):.2f}** to **{t.get('max', '?'):.2f}** | "
                                f"Average: **{t.get('mean', '?'):.2f}** | "
                                f"Typical: **{t.get('q1', 0):.2f} - {t.get('q3', 0):.2f}**")
                    skew = t.get("skewness")
                    if skew is not None and abs(skew) > 1:
                        st.warning(_skew_explanation(skew))

                    _llm_explain(api, f"target_dist_{dataset_id}", "histogram",
                                 f"{target_col} Distribution",
                                 {"target_column": target_col, "target_type": "numeric",
                                  "mean": t.get("mean"), "min": t.get("min"), "max": t.get("max"),
                                  "skewness": skew})

        else:
            # Classification target
            top_vals_raw = target_info.get("top_values", {})
            if top_vals_raw:
                first = list(top_vals_raw.values())[0]
                top_vals = (top_vals_raw if isinstance(first, dict)
                            else {k: {"count": v, "pct": 0} for k, v in top_vals_raw.items()})
            else:
                top_vals = {}

            if top_vals:
                col_chart, col_balance = st.columns([3, 1])
                with col_chart:
                    df_tv = pd.DataFrame([
                        {"Category": k, "Count": v["count"]}
                        for k, v in top_vals.items()
                    ])
                    fig = px.bar(
                        df_tv, x="Category", y="Count",
                        title=f"How Rows Are Split Across {target_col} Groups",
                        text_auto=True,
                        color="Count",
                        color_continuous_scale=CONTINUOUS_POS,
                    )
                    fig.update_layout(dragmode="pan", bargap=0.3,
                                      xaxis_title="", yaxis_title="Number of Rows")
                    st.plotly_chart(fig, use_container_width=True)

                with col_balance:
                    values = [int(v["count"]) for v in top_vals.values()]
                    if len(values) >= 2:
                        ratio = max(values) / max(min(values), 1)
                        st.markdown(f"**Groups:** {len(top_vals)}")
                        st.markdown(f"**Largest:** {list(top_vals.keys())[0]}")
                        st.markdown(f"**Smallest:** {list(top_vals.keys())[-1]}")
                        st.markdown(f"**Ratio:** {ratio:.1f}x")

                        if ratio > 5:
                            st.error(f"Highly imbalanced. The '{list(top_vals.keys())[0]}' "
                                     f"group is {ratio:.0f}x more common. The model may "
                                     "need class weighting to handle this.")
                            _caption("**Why this matters:** If one group dominates, the model "
                                     "can 'cheat' by always predicting that group. We'll adjust "
                                     "training to prevent this.")
                        elif ratio > 2:
                            st.warning(f"Moderately imbalanced ({ratio:.1f}x). "
                                       "The pipeline will apply balanced training.")
                        else:
                            st.success("Well-balanced -- the model can learn each group equally.")
                    else:
                        st.markdown(f"**Only 1 group** -- nothing to compare.")

                _llm_explain(api, f"target_cat_{dataset_id}", "bar_chart",
                             f"{target_col} Class Distribution",
                             {"target_column": target_col, "target_type": "categorical",
                              "num_categories": len(top_vals),
                              "class_counts": {k: int(v["count"]) for k, v in top_vals.items()},
                              "most_common": list(top_vals.keys())[0] if top_vals else "",
                              "ratio": ratio if len(values) >= 2 else 1})

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 3 - Relationships Between Features
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("3. Relationships Between Features")
    st.markdown("Which columns are connected to each other, and which ones "
                "influence the target the most?")

    if numeric_cols and target_col and df_preview is not None:
        num_df = df_preview[numeric_cols].select_dtypes(include=["number"]).dropna(axis=1, how="all")
        target_info = profile.get("columns", {}).get(target_col, {})

        if target_info.get("is_numeric") and target_col in num_df.columns and num_df.shape[1] >= 2:
            # Numeric target: ranked correlation bar chart
            corr = num_df.corr()
            if target_col in corr.columns:
                target_corr = corr[target_col].drop(target_col).sort_values(ascending=False)
                if len(target_corr) > 0:
                    tc_df = pd.DataFrame({
                        "Feature": target_corr.index,
                        "Influence": target_corr.values,
                    })
                    tc_df["Abs Influence"] = tc_df["Influence"].abs()
                    tc_df = tc_df.sort_values("Abs Influence", ascending=True)

                    fig = px.bar(
                        tc_df,
                        x="Influence", y="Feature",
                        orientation="h",
                        title=f"Which Numeric Columns Relate Most to {target_col}?",
                        color="Influence",
                        color_continuous_scale="RdBu_r",
                        range_color=[-1, 1],
                        text_auto=".2f",
                    )
                    fig.update_layout(dragmode="pan",
                                      yaxis={"categoryorder": "total ascending"},
                                      xaxis_title="Relationship Strength",
                                      height=35 * max(len(tc_df), 3) + 80,
                                      xaxis_range=[-1.1, 1.1])
                    fig.update_traces(textposition="outside")
                    st.plotly_chart(fig, use_container_width=True)

                    _caption("**Bars pointing right** = feature increases when the target increases. "
                             "**Bars pointing left** = feature decreases when target increases. "
                             "Longer bars = stronger influence. These are the features most likely "
                             "to drive the model's predictions.")

                    strong = tc_df[tc_df["Abs Influence"] >= 0.3]
                    if len(strong) > 0:
                        parts = [f"**{r['Feature']}** ({r['Influence']:+.2f})"
                                 for _, r in strong.sort_values("Abs Influence", ascending=False).iterrows()]
                        st.success("Strongest relationships with the target: " + ", ".join(parts[:5]))
                    else:
                        st.info("No numeric features show a strong individual relationship "
                                f"with {target_col}. The model will rely on combinations of features "
                                "and categorical columns instead.")

        elif not target_info.get("is_numeric") and target_col in df_preview.columns and num_df.shape[1] >= 1:
            # Categorical target: grouped averages
            num_cols_to_plot = [c for c in numeric_cols if c in num_df.columns][:8]
            if num_cols_to_plot:
                plot_data = df_preview[num_cols_to_plot + [target_col]].dropna(subset=[target_col])
                groups = sorted([str(g) for g in plot_data[target_col].dropna().unique()])

                stats_rows = []
                for col in num_cols_to_plot:
                    means = plot_data.groupby(target_col)[col].mean()
                    for g in groups:
                        if g in means.index:
                            stats_rows.append({
                                "Feature": col, target_col: g, "Average": round(means[g], 2)
                            })

                if stats_rows:
                    df_stats = pd.DataFrame(stats_rows)
                    fig = px.bar(
                        df_stats,
                        x="Feature", y="Average",
                        color=target_col, barmode="group",
                        title=f"How Averages Differ Across {target_col} Groups",
                        color_discrete_sequence=[PALETTE["primary"], PALETTE["accent"]],
                        text_auto=".1f",
                    )
                    fig.update_layout(dragmode="pan", xaxis_tickangle=-35,
                                      yaxis_title="Average Value", bargap=0.3)
                    st.plotly_chart(fig, use_container_width=True)

                    _caption(f"Each pair of bars compares the average for each {target_col} group. "
                             "A large gap between bars means that feature strongly influences which "
                             "group a row belongs to -- making it a good predictor.")

                    # Ranked differences
                    impact_rows = []
                    for col in num_cols_to_plot:
                        grp = plot_data.groupby(target_col)[col]
                        means = grp.mean()
                        if len(means) >= 2:
                            diff = means.iloc[1] - means.iloc[0]
                            impact_rows.append({
                                "Feature": col, "Difference": round(diff, 2),
                                "Abs Difference": abs(diff),
                            })

                    if impact_rows:
                        impact_df = pd.DataFrame(impact_rows).sort_values("Abs Difference", ascending=True)
                        fig2 = px.bar(
                            impact_df, x="Difference", y="Feature",
                            orientation="h",
                            title=f"Ranked: Which Features Differ Most Between {target_col} Groups?",
                            color="Difference",
                            color_continuous_scale="RdBu_r",
                            text_auto=".2f",
                        )
                        fig2.update_layout(dragmode="pan",
                                           yaxis={"categoryorder": "total ascending"},
                                           height=35 * len(impact_df) + 80)
                        fig2.update_traces(textposition="outside")
                        st.plotly_chart(fig2, use_container_width=True)

                        _caption("Largest gaps = features that vary most between target groups. "
                                 "These are your strongest potential predictors.")

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 4 - Data Quality Issues
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("4. Data Quality Issues")
    st.markdown("Problems that need handling before training -- the pipeline "
                "will fix these automatically where possible.")

    # ── Missing values ───────────────────────────────────────────────────────
    has_missing = any(
        info.get("null_pct", 0) > 0
        for info in profile.get("columns", {}).values()
    )

    if has_missing:
        st.markdown("**Missing Values**")
        missing_stats = []
        for col, info in profile.get("columns", {}).items():
            npct = info.get("null_pct", 0)
            if npct > 0:
                missing_stats.append({
                    "Column": col,
                    "Missing Values": info.get("null_count", 0),
                    "Percent Missing": npct,
                })

        missing_df = pd.DataFrame(missing_stats).sort_values("Percent Missing", ascending=False)

        fig = px.bar(
            missing_df,
            x="Column", y="Percent Missing",
            title="How Much Data Is Missing?",
            color="Percent Missing",
            color_continuous_scale="Reds",
            text_auto=".1f",
            range_color=[0, 100],
        )
        fig.update_layout(dragmode="pan", xaxis_tickangle=-45,
                          yaxis_title="Percent Missing")
        fig.update_traces(textposition="outside")
        st.plotly_chart(fig, use_container_width=True)

        # Explain what happens to them
        severe = missing_df[missing_df["Percent Missing"] > 30]
        moderate = missing_df[(missing_df["Percent Missing"] > 5) &
                              (missing_df["Percent Missing"] <= 30)]
        mild = missing_df[missing_df["Percent Missing"] <= 5]

        if len(severe) > 0:
            st.warning(f"**Will be dropped:** {', '.join(severe['Column'].tolist())} "
                       f"-- over 30% missing, too much to safely fill in.")
        if len(moderate) > 0:
            st.info(f"**Will be imputed (filled in):** {', '.join(moderate['Column'].tolist())} "
                    f"-- 5-30% missing. Numeric columns get the median; "
                    f"categories get the most common value.")
        if len(mild) > 0:
            st.success(f"**Minor missing** in {', '.join(mild['Column'].tolist())} "
                       f" -- under 5%, will be filled automatically.")

        _caption("**What happens to missing data?** The pipeline fills numeric gaps with "
                 "the median value and categorical gaps with the most common label. "
                 "Columns with >30% missing are dropped because filling them would be "
                 "too unreliable.")

        _llm_explain(api, f"data_quality_missing_{dataset_id}", "bar_chart",
                     "Missing Values Overview",
                     {"columns_with_missing": missing_df["Column"].tolist(),
                      "severe_drop": severe["Column"].tolist() if len(severe) > 0 else [],
                      "total_columns": len(profile.get("columns", {}))})

    else:
        st.success("No missing values in any column -- your data is complete!")

    # ── Duplicates ───────────────────────────────────────────────────────────
    if dup_count > 0:
        st.warning(f"**Duplicate Rows:** {dup_count:,} ({dup_pct:.1f}%) -- "
                   "exact copies that can skew training. The pipeline will remove them.")

    # ── Outliers ─────────────────────────────────────────────────────────────
    outlier_cols = []
    for col in numeric_cols:
        info = profile.get("columns", {}).get(col, {})
        o = _outlier_summary(info)
        if o and o[1] > 5:
            outlier_cols.append({
                "Column": col,
                "Outliers": f"{o[0]} ({o[1]:.1f}%)",
                "Outside": f"below {o[2]:.2f} or above {o[3]:.2f}" if o[2] is not None else "?",
            })

    if outlier_cols:
        st.markdown("**Unusual Values (Outliers)**")
        st.dataframe(pd.DataFrame(outlier_cols), use_container_width=True, hide_index=True)
        _caption("Outliers are extreme values far outside the normal range. "
                 "A few are usually fine, but many can confuse the model. "
                 "The pipeline can cap extreme values to reduce their impact.")

    # ── Near-zero variance ──────────────────────────────────────────────────
    try:
        eda = api.get_dataset_eda(dataset_id)
        nzv = eda.get("near_zero_variance_columns", [])
        if nzv:
            st.warning(f"**Near-zero variance columns:** {', '.join(nzv)}. "
                       "These barely change across rows -- they add almost no "
                       "information and may be dropped.")
    except Exception:
        pass

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 5 - Feature Importance / Signal Strength (pre-training)
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("5. Feature Importance -- Pre-Training Preview")
    st.markdown("Even before training, we can rank features by how much they "
                "seem to relate to the target. This helps decide which columns "
                "to keep and which might be redundant.")

    if numeric_cols and target_col and df_preview is not None:
        num_df = df_preview[numeric_cols].select_dtypes(include=["number"]).dropna(axis=1, how="all")
        target_info = profile.get("columns", {}).get(target_col, {})

        if target_info.get("is_numeric") and target_col in num_df.columns and num_df.shape[1] >= 2:
            corr = num_df.corr()
            if target_col in corr.columns:
                tc = corr[target_col].drop(target_col).abs().sort_values(ascending=False)
                if len(tc) > 0:
                    fi_df = pd.DataFrame({
                        "Feature": tc.index, "Signal Strength": tc.values
                    })
                    # Sort ascending for horizontal bar
                    fi_df = fi_df.sort_values("Signal Strength", ascending=True)

                    fig = px.bar(
                        fi_df,
                        x="Signal Strength", y="Feature",
                        orientation="h",
                        title="Which Features Carry the Most Signal?",
                        color="Signal Strength",
                        color_continuous_scale="Blues",
                        text_auto=".3f",
                    )
                    fig.update_layout(dragmode="pan",
                                      yaxis={"categoryorder": "total ascending"},
                                      height=30 * max(len(fi_df), 3) + 80,
                                      xaxis_title="Absolute Correlation with Target",
                                      xaxis_range=[0, 1.05])
                    fig.update_traces(textposition="outside")
                    st.plotly_chart(fig, use_container_width=True)

                    # Plain language
                    top3 = fi_df.sort_values("Signal Strength", ascending=False).head(3)
                    parts = [f"**{r['Feature']}** ({r['Signal Strength']:.3f})"
                             for _, r in top3.iterrows()]
                    st.success("Top signals: " + ", ".join(parts) + ".")
                    _caption("Signal strength measures how much a feature alone can tell us "
                             "about the target. Higher = more useful for prediction. "
                             "Features with very low signal may still contribute in combination "
                             "with others.")

        elif not target_info.get("is_numeric") and target_col in df_preview.columns:
            # For classification, show which numeric features best separate the groups
            num_cols_to_plot = [c for c in numeric_cols if c in num_df.columns][:10]
            if num_cols_to_plot and target_col in df_preview.columns:
                plot_data = df_preview[num_cols_to_plot + [target_col]].dropna(subset=[target_col])
                impact_rows = []
                for col in num_cols_to_plot:
                    grp = plot_data.groupby(target_col)[col]
                    means = grp.mean()
                    if len(means) >= 2:
                        impact_rows.append({
                            "Feature": col,
                            "Separation Power": round(abs(means.iloc[1] - means.iloc[0]), 3),
                        })

                if impact_rows:
                    fi_df = pd.DataFrame(impact_rows).sort_values("Separation Power", ascending=True)
                    fig = px.bar(
                        fi_df, x="Separation Power", y="Feature",
                        orientation="h",
                        title="Which Features Best Separate Target Groups?",
                        color="Separation Power",
                        color_continuous_scale="Blues",
                        text_auto=".3f",
                    )
                    fig.update_layout(dragmode="pan",
                                      yaxis={"categoryorder": "total ascending"},
                                      height=30 * max(len(fi_df), 3) + 80)
                    fig.update_traces(textposition="outside")
                    st.plotly_chart(fig, use_container_width=True)

                    top3 = fi_df.sort_values("Separation Power", ascending=False).head(3)
                    parts = [f"**{r['Feature']}** ({r['Separation Power']:.3f})"
                             for _, r in top3.iterrows()]
                    st.success("Strongest predictors: " + ", ".join(parts) + ".")

        elif num_df.shape[1] < 2:
            st.info("Not enough numeric features to compute signal strength.")
    else:
        st.info("No numeric features or target column selected -- cannot compute signal strength.")

    # Categorical signal: show correlation with target via Cramer's V or similar
    if cat_cols and target_col and target_col in cat_cols and df_preview is not None:
        non_target_cat = [c for c in cat_cols if c != target_col][:5]
        if non_target_cat:
            st.markdown("**Categorical Signal Check**")
            st.markdown("Do certain categories tend to predict the target group? "
                        "The table below shows how the target distributes across each category.")
            for col in non_target_cat:
                if col in df_preview.columns and target_col in df_preview.columns:
                    try:
                        ct = pd.crosstab(df_preview[col], df_preview[target_col], normalize="index")
                        fig = px.imshow(
                            ct, text_auto=".0%",
                            color_continuous_scale="Blues",
                            title=f"Target Distribution by {col}",
                            labels={"x": target_col, "y": col, "color": "Proportion"},
                            aspect="auto",
                        )
                        fig.update_layout(dragmode="pan", height=250)
                        st.plotly_chart(fig, use_container_width=True)
                        _caption(f"The chart shows, for each value of {col}, what share of rows "
                                 f"falls into each {target_col} group. "
                                 "Wide variation across rows = strong signal.")
                    except Exception:
                        pass

    st.divider()

    # ═══════════════════════════════════════════════════════════════════════════
    #  SECTION 6 - Train-Ready Summary
    # ═══════════════════════════════════════════════════════════════════════════

    st.subheader("6. Train-Ready Summary")
    st.markdown("Here is what we found and what the pipeline will do about it.")

    summary_items = []

    # Target info
    if target_col:
        target_info = profile.get("columns", {}).get(target_col, {})
        if target_info.get("is_numeric"):
            summary_items.append(
                f"Target **{target_col}** is numeric (regression), "
                f"ranging from {target_info.get('min', '?'):.2f} to {target_info.get('max', '?'):.2f}."
            )
            skew = target_info.get("skewness")
            if skew is not None and abs(skew) > 1:
                summary_items.append(
                    f"Target is skewed ({skew:.2f}) -- the model may predict extreme values less accurately."
                )
        else:
            top_vals_raw = target_info.get("top_values", {})
            if top_vals_raw:
                vals = list(top_vals_raw.values())
                if vals:
                    first = vals[0]
                    counts = [v["count"] if isinstance(v, dict) else v for v in vals]
                    max_c = max(counts)
                    min_c = min(counts)
                    ratio = max_c / max(min_c, 1)
                    if ratio > 5:
                        summary_items.append(
                            f"Target **{target_col}** is imbalanced ({ratio:.0f}x between largest "
                            f"and smallest group) -- class weighting will be applied during training."
                        )
                    else:
                        summary_items.append(
                            f"Target **{target_col}** is reasonably balanced ({ratio:.1f}x ratio)."
                        )

    # Missing data
    total_missing = sum(info.get("null_count", 0) for info in profile.get("columns", {}).values())
    if total_missing > 0:
        cols_dropped = []
        cols_imputed = []
        for col, info in profile.get("columns", {}).items():
            npct = info.get("null_pct", 0)
            if npct > 30:
                cols_dropped.append(col)
            elif npct > 0:
                cols_imputed.append(col)
        if cols_dropped:
            summary_items.append(f"{len(cols_dropped)} column(s) with >30% missing will be dropped: "
                                 f"{', '.join(cols_dropped)}.")
        if cols_imputed:
            summary_items.append(f"{len(cols_imputed)} column(s) will have missing values filled in "
                                 f"({', '.join(cols_imputed)}).")
    else:
        summary_items.append("No missing values -- all columns are complete.")

    # Duplicates
    if dup_count > 0:
        summary_items.append(f"{dup_count:,} duplicate rows ({dup_pct:.1f}%) will be removed.")

    # Outliers
    outlier_col_names = [o["Column"] for o in outlier_cols if o.get("Outliers")]
    if outlier_col_names:
        summary_items.append(f"{len(outlier_col_names)} column(s) have notable outliers "
                             f"({', '.join(outlier_col_names[:5])}){'...' if len(outlier_col_names) > 5 else ''} "
                             f"-- the pipeline can cap extreme values.")

    # Show the summary
    for item in summary_items:
        st.markdown(f"- {item}")

    # LLM auto-generated summary
    _llm_explain(api, f"train_ready_{dataset_id}", "summary",
                 "Train-Ready Action Plan",
                 {"summary_items": summary_items,
                  "target_column": target_col,
                  "num_rows": num_rows, "num_columns": num_cols})

    st.success("The pipeline is configured to handle all of the above automatically. "
               "You can proceed to training.")

    # ═══════════════════════════════════════════════════════════════════════════
    #  Technical toggle (optional deeper view)
    # ═══════════════════════════════════════════════════════════════════════════
    st.divider()
    show_tech = st.checkbox("Show Technical Details",
                            help="Reveal the correlation heatmap, full histograms, "
                                 "skewness table, and class-wise stats.")

    if show_tech:
        st.subheader("Technical Details")

        # Full correlation heatmap
        if len(numeric_cols) >= 2 and df_preview is not None:
            num_df = df_preview[numeric_cols].select_dtypes(include=["number"]).dropna(axis=1, how="all")
            if num_df.shape[1] >= 2:
                corr = num_df.corr()
                corr_cols = corr.columns.tolist()[:20]
                corr = corr.loc[corr_cols, corr_cols]
                fig = px.imshow(
                    corr, text_auto=".2f",
                    color_continuous_scale="RdBu_r",
                    title="Pearson Correlation Matrix",
                    zmin=-1, zmax=1, aspect="auto",
                )
                fig.update_layout(dragmode="pan", height=600)
                st.plotly_chart(fig, use_container_width=True)

        # Full histograms
        if numeric_cols and df_preview is not None:
            cols_to_show = numeric_cols[:9]
            if cols_to_show:
                n_rows = (len(cols_to_show) + 2) // 3
                fig = make_subplots(
                    rows=n_rows, cols=3,
                    subplot_titles=cols_to_show,
                    vertical_spacing=0.12, horizontal_spacing=0.08,
                )
                for idx, col in enumerate(cols_to_show):
                    r = (idx // 3) + 1
                    c = (idx % 3) + 1
                    if col in df_preview.columns:
                        clean = df_preview[col].dropna()
                        if len(clean) > 0:
                            fig.add_trace(
                                go.Histogram(x=clean, name=col, opacity=0.75,
                                             marker_line_width=1, nbinsx=30,
                                             marker_color=PALETTE["primary"]),
                                row=r, col=c,
                            )
                fig.update_layout(height=220 * n_rows + 40, showlegend=False,
                                  dragmode="pan", bargap=0.05)
                fig.update_xaxes(title_text="Value")
                fig.update_yaxes(title_text="Count")
                st.plotly_chart(fig, use_container_width=True)

        # Skewness table
        if numeric_cols:
            skew_rows = []
            for col in numeric_cols:
                info = profile.get("columns", {}).get(col, {})
                skew = info.get("skewness")
                kurt = info.get("kurtosis")
                if skew is not None:
                    skew_rows.append({
                        "Column": col,
                        "Skewness": round(skew, 3),
                        "Direction": "Right-skewed" if skew > 1 else (
                            "Left-skewed" if skew < -1 else "Symmetric"),
                        "Kurtosis": round(kurt, 3) if kurt is not None else "-",
                    })
            if skew_rows:
                st.markdown("**Skewness & Distribution Shape**")
                st.dataframe(pd.DataFrame(skew_rows), use_container_width=True, hide_index=True)

        # Raw data peek
        with st.expander("Preview Raw Data (first 20 rows)"):
            df_small = _load_data(20)
            if df_small is not None:
                st.dataframe(df_small, use_container_width=True)
