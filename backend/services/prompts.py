"""Editable prompt templates for LLM features.

Each template is a function that receives structured context and returns
a list of OpenAI-format messages (system + user). This makes it easy
to tune prompts without touching the rest of the codebase.
"""

from typing import Optional


def build_graph_explanation_messages(
    chart_type: str,
    chart_title: str,
    data_summary: dict,
) -> list[dict]:
    """Build messages for explaining a single data-visualisation chart.

    Parameters
    ----------
    chart_type : str
        e.g. "bar_chart", "histogram", "box_plot", "heatmap", "grouped_bar"
    chart_title : str
        The chart's title as displayed in the UI.
    data_summary : dict
        A JSON-serialisable dict with the key stats the chart conveys
        (e.g. column names, missing %, mean, correlations, class counts).
    """
    system_msg = {
        "role": "system",
        "content": (
            "You are a data analyst explaining charts to a non-technical "
            "business stakeholder. You use plain, simple language — no jargon, "
            "no equations, no markdown formatting. "
            "Keep every explanation to 2–4 concise sentences covering:\n"
            "1. What the graph shows.\n"
            "2. The key takeaway or number to remember.\n"
            "3. Why it matters for the machine-learning model (e.g. 'We'll need "
            "to handle this before training').\n"
            "Do not repeat the chart title back. Do not use phrases like "
            "'Based on the data' or 'The graph indicates'. Just state the insight."
        ),
    }

    user_msg = {
        "role": "user",
        "content": (
            f"Chart: {chart_title}\n"
            f"Type: {chart_type}\n"
            f"Data summary: {data_summary}\n\n"
            "Explain this chart in 2–4 plain sentences:"
        ),
    }

    return [system_msg, user_msg]


def _format_column_detail(name: str, info: dict) -> str:
    """Format a single column's stats into a concise single line."""
    dtype = info.get("dtype", "?")
    null_pct = info.get("null_pct", 0)
    n_unique = info.get("n_unique", 0)

    parts = [f"{name} ({dtype})"]

    # Missing
    flag_str = " (missing>5%)" if null_pct > 5 else ""
    parts.append(f"null={null_pct}%{flag_str}")

    # Numeric-specific
    if info.get("is_numeric"):
        mean = info.get("mean")
        std = info.get("std")
        if mean is not None:
            parts.append(f"mean={mean:.2f}")
        if std is not None:
            parts.append(f"std={std:.2f}")

        min_v = info.get("min")
        max_v = info.get("max")
        if min_v is not None and max_v is not None:
            parts.append(f"range=[{min_v:.2f}, {max_v:.2f}]")

        skew = info.get("skewness")
        if skew is not None:
            skew_flag = " HIGHLY_SKEWED" if info.get("is_highly_skewed") else ""
            parts.append(f"skew={skew:.2f}{skew_flag}")

        outlier_pct = info.get("outlier_pct")
        if outlier_pct is not None and outlier_pct > 0:
            parts.append(f"outliers={outlier_pct}%")

        pcts = info.get("percentiles", {})
        if pcts:
            parts.append(f"p50={pcts.get('p50', 0):.2f} p90={pcts.get('p90', 0):.2f}")

    # Categorical-specific
    if info.get("is_categorical"):
        parts.append(f"unique={n_unique}")
        top_values = info.get("top_values") or {}
        if top_values:
            top_label, top_stats = next(iter(top_values.items()))
            top_pct = top_stats.get("pct")
            parts.append(f"top='{top_label}' ({top_pct}%)")

    return "  - " + " | ".join(parts)


def _build_context_block(
    dataset_context: Optional[dict],
    model_context: Optional[dict],
    rag_context: Optional[dict],
) -> str:
    """Build the full CONTEXT block as a single string.

    This is the only place the AI sees actual data about the dataset,
    model, preprocessing, and past knowledge.  Every piece of information
    here comes from real computation (profiling, EDA, training).
    """
    blocks = []

    # ── RAG context ────────────────────────────────────────────────────────
    if rag_context and rag_context.get("has_context"):
        rag_sections = []

        qa_items = rag_context.get("qa_context", [])
        if qa_items:
            qa_lines = ["=== RAG: PAST Q&A (retrieved from earlier sessions) ==="]
            for i, item in enumerate(qa_items[:3], 1):
                qa_lines.append(
                    f"  {i}. Q: {item['question']}"
                )
                qa_lines.append(f"     A: {item['answer'][:300]}")
                sim = item.get("similarity", 0)
                qa_lines.append(f"     (relevance: {sim:.0%})")
            rag_sections.append("\n".join(qa_lines))

        col_items = rag_context.get("column_context", [])
        if col_items:
            col_lines = ["=== RAG: COLUMN NOTES (user descriptions) ==="]
            for item in col_items:
                col_lines.append(
                    f"  - {item['column_name']}: {item['description']}"
                )
            rag_sections.append("\n".join(col_lines))

        note_items = rag_context.get("run_notes_context", [])
        if note_items:
            note_lines = ["=== RAG: EXPERIMENT NOTES (past learnings) ==="]
            for item in note_items:
                note_lines.append(f"  - {item['content'][:200]}")
            rag_sections.append("\n".join(note_lines))

        if rag_sections:
            blocks.append(
                "============== RAG CONTEXT ==============\n"
                + "\n\n".join(rag_sections)
                + "\n============ END RAG CONTEXT ============"
            )

    # ── Dataset overview ─────────────────────────────────────────────────
    if dataset_context:
        ds = dataset_context
        lines = ["=============== DATASET OVERVIEW ==============="]

        # Basic info
        lines.append(
            f"File: {ds.get('filename', 'N/A')} | "
            f"Rows: {ds.get('num_rows', '?')} | "
            f"Columns: {ds.get('num_columns', '?')} | "
            f"Memory: {ds.get('memory_usage_mb', '?')} MB"
        )
        lines.append(
            f"Target: {ds.get('target_column', 'Not set')} | "
            f"Task: {ds.get('task_type', 'Not set')} | "
            f"Metric: {ds.get('primary_metric', 'Not set')}"
        )
        if ds.get("split_strategy"):
            lines.append(f"Split strategy: {ds['split_strategy']}")
        if ds.get("excluded_columns"):
            lines.append(
                f"Excluded columns: {', '.join(ds['excluded_columns'])}"
            )
        if ds.get("notes"):
            lines.append(f"User notes: {ds['notes']}")
        if ds.get("duplicate_rows", {}).get("count", 0) > 0:
            dup = ds["duplicate_rows"]
            lines.append(f"Duplicate rows: {dup['count']} ({dup.get('pct', 0)}%)")

        # Preprocessing pipeline
        prep = ds.get("preprocessing")
        if prep:
            lines.append("\n-- Preprocessing Pipeline --")
            lines.append(prep)

        # All columns with full stats
        cols = ds.get("columns", {})
        if cols:
            lines.append(f"\n-- All Columns ({len(cols)}) --")
            for name, info in cols.items():
                lines.append(_format_column_detail(name, info))

        # Correlation with target
        corr_target = ds.get("correlation_with_target", [])
        if corr_target:
            lines.append("\n-- Correlation with Target --")
            for c in corr_target[:10]:
                lines.append(
                    f"  - {c['feature']}: r={c['correlation']:.4f} "
                    f"({c['strength']} {c['direction']})"
                )

        # Highly correlated feature pairs
        high_corr = ds.get("highly_correlated_pairs", [])
        if high_corr:
            lines.append("\n-- Highly Correlated Feature Pairs (|r| >= 0.7) --")
            for pair in high_corr[:10]:
                lines.append(
                    f"  - {pair['col1']} <-> {pair['col2']}: r={pair['correlation']:.4f} "
                    f"({pair['strength']}, {pair['direction']})"
                )

        # Near-zero variance
        nzv = ds.get("near_zero_variance_columns", [])
        if nzv:
            lines.append(
                f"\n-- Near-Zero Variance Columns --\n  {', '.join(nzv)}"
            )

        # Column type summary
        num_cols = ds.get("numeric_columns", [])
        cat_cols = ds.get("categorical_columns", [])
        dt_cols = ds.get("datetime_columns", [])
        lines.append(
            f"\n-- Column Type Summary --\n"
            f"  Numeric: {len(num_cols)} | Categorical: {len(cat_cols)} | "
            f"Datetime: {len(dt_cols)}"
        )

        blocks.append("\n".join(lines))

    # ── Model context ─────────────────────────────────────────────────────
    if model_context:
        mc = model_context
        lines = ["=============== MODEL DETAILS ==============="]

        lines.append(
            f"Algorithm: {mc.get('model_type', 'N/A')} | "
            f"Status: {mc.get('status', 'N/A')}"
        )

        metrics = mc.get("metrics", {})
        if metrics:
            lines.append("\n-- Performance Metrics --")
            for k, v in metrics.items():
                if isinstance(v, (int, float)):
                    lines.append(f"  - {k}: {v:.4f}")
                elif isinstance(v, dict):
                    lines.append(f"  - {k}: {v}")
                else:
                    lines.append(f"  - {k}: {v}")

            # Confusion matrix if present
            cm = metrics.get("confusion_matrix")
            if cm and isinstance(cm, list):
                lines.append("\n-- Confusion Matrix --")
                for row in cm:
                    lines.append(f"  {row}")

        # All feature importance (not just top 5)
        fi = mc.get("feature_importance", {})
        if fi:
            sorted_fi = sorted(fi.items(), key=lambda x: abs(x[1]), reverse=True)
            lines.append(f"\n-- Feature Importance (all {len(sorted_fi)} features) --")
            for feat_name, imp_val in sorted_fi[:20]:
                bars = "#" * max(1, min(20, int(abs(imp_val) * 20)))
                lines.append(f"  {feat_name:<30s} {imp_val:+.4f}  {bars}")
            if len(sorted_fi) > 20:
                lines.append(f"  ... and {len(sorted_fi) - 20} more features (use get_full_feature_importance tool)")

        blocks.append("\n".join(lines))

    if not blocks:
        return "No dataset or model loaded yet."

    return "\n\n".join(blocks)


def build_qa_messages(
    dataset_context: Optional[dict],
    model_context: Optional[dict],
    history: list[dict],
    user_question: str,
    rag_context: Optional[dict] = None,
) -> list[dict]:
    """Build messages for the AI Q&A chat.

    Parameters
    ----------
    dataset_context : dict or None
        Schema, column stats, row count, data quality info, preprocessing
        description, EDA data (correlations, etc.).
    model_context : dict or None
        Algorithm, hyperparameters, metrics, feature importance.
    history : list[dict]
        Previous messages in OpenAI format (role/content).
    user_question : str
        The user's latest question.
    rag_context : dict or None
        Retrieved RAG context from past Q&A, column descriptions, and run notes.
        Keys: qa_context, column_context, run_notes_context.
    """
    context_block = _build_context_block(dataset_context, model_context, rag_context)

    system_msg = {
        "role": "system",
        "content": (
            "You are a data-science AI assistant integrated into an ML Dashboard. "
            "You have access to the REAL dataset profile, preprocessing pipeline, "
            "EDA statistics, and trained model details shown below in the CONTEXT block.\n\n"
            "CRITICAL RULES:\n"
            "1. USE THE CONTEXT — The CONTEXT block below contains the ACTUAL data "
            "from the user's dataset and model. Every statistic, column name, skew "
            "value, outlier percentage, correlation coefficient, and feature importance "
            "comes from real computation. Refer to these numbers directly. "
            "Do NOT make up numbers or use generic placeholders.\n"
            "2. The preprocessing pipeline steps described in the CONTEXT are the "
            "ACTUAL transformations the data goes through. Reference them accurately.\n"
            "3. If you do not have enough information in the CONTEXT block to answer "
            "a specific question, use one of the available tools (get_column_details, "
            "get_full_feature_importance, get_subgroup_performance) to fetch the data. "
            "Do NOT guess or make up statistics.\n"
            "4. Use plain, clear language. Be specific — mention actual column names "
            "and numbers from the context.\n"
            "5. Be concise but informative (2-4 paragraphs).\n"
            "6. If no dataset is loaded, politely suggest uploading one.\n"
            "7. When relevant, suggest 1 follow-up question the user might ask next.\n\n"
            f"CONTEXT:\n{context_block}"
        ),
    }

    # Truncate history to last 6 turns for token budget
    recent_history = history[-6:] if history else []

    messages = [system_msg] + recent_history + [
        {"role": "user", "content": user_question}
    ]
    return messages
