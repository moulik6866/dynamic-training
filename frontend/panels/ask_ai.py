"""Page - Ask AI: chat with an LLM about your dataset and trained model."""

import streamlit as st

# ── Styling constants ────────────────────────────────────────────────────────
_PALETTE = {
    "primary": "#2E86AB",
    "primary_dark": "#1A5F7A",
    "primary_light": "#E8F4F8",
    "user_bg": "#DCF8C6",
    "ai_bg": "#FFFFFF",
    "border": "#E0E0E0",
    "text_secondary": "#666666",
    "shadow": "rgba(0,0,0,0.06)",
}

_SUGGESTIONS = [
    " What are the main data quality issues?",
    " Which columns are most important for predictions?",
    " How does the model perform across different groups?",
    " What does class imbalance mean and how was it handled?",
    " Are there any features I should exclude?",
]

_WELCOME_MESSAGE = (
    "👋 **Hi! I'm your ML assistant.**\n\n"
    "I can help you understand your dataset and model. Try asking about:\n\n"
    "• Data quality issues or missing values\n"
    "• Feature importance and model performance\n"
    "• Recommendations for improving your model\n\n"
    "Select a **dataset** and/or **model run** above to give me context, "
    "then ask away!"
)


def _inject_chat_css():
    """Inject custom CSS for a polished chat look."""
    st.markdown(
        f"""
        <style>
        /* Main chat container */
        [data-testid="stChatMessageContent"] p {{
            margin-bottom: 0.25rem;
        }}

        /* User message styling */
        [data-testid="stChatMessage"][data-testid="user-message"] {{
            background-color: {_PALETTE["user_bg"]};
        }}

        /* Scrollable chat area */
        .chat-scroll-container {{
            max-height: 55vh;
            overflow-y: auto;
            padding-right: 0.5rem;
            margin-bottom: 0.5rem;
        }}

        /* Context bar */
        .context-bar {{
            background: {_PALETTE["primary_light"]};
            border: 1px solid {_PALETTE["border"]};
            border-radius: 10px;
            padding: 0.6rem 1rem;
            font-size: 0.85rem;
            margin-bottom: 1rem;
            display: flex;
            align-items: center;
            gap: 1rem;
            flex-wrap: wrap;
        }}
        .context-bar .label {{
            color: {_PALETTE["text_secondary"]};
            font-weight: 600;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }}
        .context-bar .value {{
            font-weight: 500;
        }}
        .context-bar .badge {{
            display: inline-block;
            background: {_PALETTE["primary"]};
            color: white;
            font-size: 0.7rem;
            padding: 0.15rem 0.6rem;
            border-radius: 99px;
            font-weight: 600;
        }}
        .context-bar .badge-off {{
            display: inline-block;
            background: #E0E0E0;
            color: #888;
            font-size: 0.7rem;
            padding: 0.15rem 0.6rem;
            border-radius: 99px;
            font-weight: 600;
        }}

        /* Suggestion chips */
        .suggestion-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-bottom: 0.75rem;
        }}
        .suggestion-row button {{
            font-size: 0.8rem !important;
            padding: 0.3rem 0.8rem !important;
            border-radius: 99px !important;
            border: 1px solid {_PALETTE["border"]} !important;
            background: white !important;
            transition: all 0.15s ease !important;
        }}
        .suggestion-row button:hover {{
            border-color: {_PALETTE["primary"]} !important;
            background: {_PALETTE["primary_light"]} !important;
        }}

        </style>
        """,
        unsafe_allow_html=True,
    )


def _chat_message(role: str, content: str):
    """Render a chat bubble using Streamlit's native component."""
    avatar = "🧑‍💻" if role == "user" else "🤖"
    with st.chat_message(role, avatar=avatar):
        st.markdown(content)


def _llm_available(api) -> bool:
    """Check if LLM is configured — uses /llm/status (no API call)."""
    try:
        resp = api._get("/llm/status")
        return resp.get("available", False)
    except Exception:
        return False


def _auto_scroll_to_bottom():
    """Inject JS to scroll the chat container to the bottom."""
    st.markdown(
        """
        <script>
        (function(){
            const containers = parent.document.querySelectorAll('[data-testid="stVerticalBlock"]');
            for (const c of containers) {
                if (c.scrollHeight > c.clientHeight) {
                    c.scrollTop = c.scrollHeight;
                }
            }
        })();
        </script>
        """,
        unsafe_allow_html=True,
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Main render
# ═══════════════════════════════════════════════════════════════════════════════

def render(api):
    st.title("💬 Ask AI")
    st.markdown(
        "Chat with an AI assistant about your dataset or trained model "
        "in plain English."
    )

    _inject_chat_css()

    # ── Check LLM availability ──────────────────────────────────────────────
    if not _llm_available(api):
        st.warning(
            "🧠 **AI assistant is not configured.**\n\n"
            "Set the `GROQ_API_KEY` environment variable on the backend "
            "and restart the API server."
        )
        st.info(
            "Once configured, you'll be able to ask questions like:\n"
            "- *What's the biggest data quality issue?*\n"
            "- *Which features are most important for predictions?*\n"
            "- *How accurate is the model?*"
        )
        return

    # ── RAG availability indicator ──────────────────────────────────────────
    rag_available = False
    try:
        # Quick test: try an empty column description call to check if
        # the embedding endpoint is configured. A 502 means no OPENAI_API_KEY.
        # We just look for any dataset to test with.
        test_ds_list = api.list_datasets()
        if test_ds_list:
            test_ds_id = test_ds_list[0]["id"]
            test_resp = api.get_column_descriptions(test_ds_id)
            rag_available = True
    except Exception:
        rag_available = False

    # ── Sidebar controls ────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### ⚙️ Chat Settings")

        # Clear chat button
        col_a, col_b = st.columns([1, 1])
        with col_a:
            if st.button("🗑️ Clear Chat", use_container_width=True):
                st.session_state.ai_messages = []
                st.rerun()

        with col_b:
            if st.button("🔄 New Chat", use_container_width=True):
                st.session_state.ai_messages = [
                    {"role": "assistant", "content": _WELCOME_MESSAGE}
                ]
                st.rerun()

        st.divider()

        # Dataset selector
        st.markdown("**📁 Dataset context**")
        datasets = api.list_datasets()
        ds_options = {f"{d['filename']}": d["id"] for d in datasets}
        ds_labels = ["— None —"] + list(ds_options.keys())
        sel_ds = st.selectbox(
            "Dataset",
            ds_labels,
            index=0,
            key="ai_ds_sel",
            label_visibility="collapsed",
        )
        dataset_id = ds_options.get(sel_ds)

        # Run selector
        st.markdown("**🤖 Model context**")
        runs = api.list_runs()
        done_runs = [r for r in runs if r["status"] == "done"]
        run_options = {}
        for r in done_runs:
            created = r.get("created_at", "")[:10] if r.get("created_at") else ""
            label = f"Run #{r['id']} - {r['target_column']}"
            if created:
                label += f" ({created})"
            run_options[label] = r["id"]
        run_labels = ["— None —"] + list(run_options.keys())
        sel_run = st.selectbox(
            "Run",
            run_labels,
            index=0,
            key="ai_run_sel",
            label_visibility="collapsed",
        )
        run_id = run_options.get(sel_run)

        # ── RAG status ─────────────────────────────────────────────────────
        st.divider()
        if rag_available:
            st.success("🧠 **RAG active** — AI can recall past conversations")
        else:
            st.info(
                "🧠 **RAG disabled** — set `OPENAI_API_KEY` in `.env` "
                "to enable cross-session memory & column context"
            )

    # ── Context indicator bar ───────────────────────────────────────────────
    ds_label = sel_ds if sel_ds and sel_ds != "— None —" else None
    run_label = sel_run if sel_run and sel_run != "— None —" else None

    context_parts = []
    if ds_label:
        context_parts.append(
            f'<span class="badge">📁 {ds_label}</span>'
        )
    else:
        context_parts.append(
            '<span class="badge-off">📁 No dataset</span>'
        )
    if run_label:
        context_parts.append(
            f'<span class="badge">🤖 {run_label}</span>'
        )
    else:
        context_parts.append(
            '<span class="badge-off">🤖 No model</span>'
        )

    st.markdown(
        f'<div class="context-bar">'
        f'<span class="label">Context:</span>'
        f'{" ".join(context_parts)}'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Initialise chat history ─────────────────────────────────────────────
    if "ai_messages" not in st.session_state:
        st.session_state.ai_messages = [
            {"role": "assistant", "content": _WELCOME_MESSAGE}
        ]

    # ── Suggested questions (as clickable chips that auto-submit) ────────────
    st.markdown(
        '<div class="suggestion-row">',
        unsafe_allow_html=True,
    )
    sug_cols = st.columns(len(_SUGGESTIONS))
    clicked_suggestion = None
    for i, sug in enumerate(_SUGGESTIONS):
        if sug_cols[i].button(
            sug, key=f"sug_{i}", use_container_width=True
        ):
            clicked_suggestion = sug
    st.markdown("</div>", unsafe_allow_html=True)

    st.divider()

    # ── Chat area ───────────────────────────────────────────────────────────
    chat_container = st.container()

    with chat_container:
        if not st.session_state.ai_messages:
            st.info(
                "💡 **No messages yet.** Select a dataset or model from the sidebar "
                "and ask a question above!"
            )
        else:
            for msg in st.session_state.ai_messages:
                _chat_message(msg["role"], msg["content"])

    # ── Auto-scroll to bottom if last message is from assistant ─────────────
    if st.session_state.ai_messages:
        last = st.session_state.ai_messages[-1]
        if last["role"] == "assistant":
            _auto_scroll_to_bottom()

    # ── Input area ──────────────────────────────────────────────────────────
    user_input = st.chat_input(
        "Ask about your data or model...",
        key="ai_input",
    )

    # Handle suggestion click — submit immediately
    if clicked_suggestion:
        user_input = clicked_suggestion

    if user_input:
        # Add user message to history
        st.session_state.ai_messages.append(
            {"role": "user", "content": user_input}
        )

        # Build history for API (last 6 turns, exclude welcome message)
        api_history = []
        for m in st.session_state.ai_messages[-8:]:
            if m["role"] in ("user", "assistant"):
                api_history.append(
                    {"role": m["role"], "content": m["content"]}
                )

        # Call the LLM with a live status indicator
        try:
            with st.status("🤔 **Thinking...**", expanded=True) as status:
                status.write("Analyzing your question...")
                resp = api.ask_llm(
                    question=user_input,
                    dataset_id=dataset_id,
                    run_id=run_id,
                    history=api_history[:-1],  # exclude current question
                )
                answer = resp.get("answer", "🤖 No response received.")
                rag_context = resp.get("rag_context", {})

                # Build RAG sources section if context was retrieved
                sources_parts = []
                has_context = rag_context.get("has_context", False)

                if has_context:
                    qa_items = rag_context.get("qa_context", [])
                    col_items = rag_context.get("column_context", [])
                    note_items = rag_context.get("run_notes_context", [])

                    source_lines = ["📚 **Sources retrieved from your history:**\n"]

                    if qa_items:
                        source_lines.append(f"**Past Q&A** ({len(qa_items)} found):")
                        for item in qa_items:
                            sim = item.get("similarity", 0)
                            source_lines.append(
                                f"- Q: _{item['question'][:80]}{'...' if len(item['question']) > 80 else ''}_ "
                                f"(match: {sim:.0%})"
                            )
                        source_lines.append("")

                    if col_items:
                        source_lines.append("**Column Descriptions:**")
                        for item in col_items:
                            source_lines.append(
                                f"- **{item['column_name']}**: {item['description'][:100]}"
                            )
                        source_lines.append("")

                    if note_items:
                        source_lines.append("**Experiment Notes:**")
                        for item in note_items:
                            source_lines.append(f"- {item['content'][:100]}")
                        source_lines.append("")

                    sources_text = "\n".join(source_lines)
                    sources_parts.append(sources_text)

                # If has RAG context, append it as a collapsible section
                if sources_parts:
                    sources_html = "\n".join(sources_parts)
                    answer_with_sources = (
                        answer
                        + "\n\n<details>\n"
                        + "<summary>📚 Sources & context</summary>\n\n"
                        + sources_html
                        + "\n</details>"
                    )
                else:
                    answer_with_sources = answer

                status.update(label="✅ **Response ready**", state="complete")

        except Exception as e:
            answer_with_sources = (
                f"⚠️ **Sorry, something went wrong.**\n\n"
                f"```\n{str(e)}\n```\n\n"
                f"Please try again or select a different dataset/model."
            )

        # Add assistant response to history
        st.session_state.ai_messages.append(
            {"role": "assistant", "content": answer_with_sources}
        )

        # Rerun to refresh the chat display
        st.rerun()
