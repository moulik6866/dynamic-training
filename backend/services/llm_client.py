"""Reusable LLM client — wraps the OpenAI-compatible API (e.g. Groq)
with configurable model, error handling, and optional streaming support.

Environment Variables:
    GROQ_API_KEY     - Your Groq API key
    LLM_MODEL        - Model name (default: llama-3.3-70b-versatile)
    LLM_BASE_URL     - Optional API base URL
                        (default: https://api.groq.com/openai/v1)
    LLM_MAX_TOKENS   - Maximum response tokens (default: 512)
"""

import logging
import os
from typing import Optional

import httpx
from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMClient:
    """Lightweight wrapper around an OpenAI-compatible chat completion API."""

    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY", "")
        model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        base_url = os.getenv(
            "LLM_BASE_URL",
            "https://api.groq.com/openai/v1",
        )
        max_tokens = int(os.getenv("LLM_MAX_TOKENS", "512"))

        self.model = model
        self.max_tokens = max_tokens
        self._available = bool(api_key)

        if self._available:
            self._client = OpenAI(
                api_key=api_key,
                base_url=base_url,
                http_client=httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0)),
            )

            logger.info(
                "LLM client initialized - model=%s base_url=%s",
                self.model,
                base_url,
            )
        else:
            self._client = None
            logger.warning(
                "GROQ_API_KEY not set - LLM features will be disabled."
            )

    @property
    def available(self) -> bool:
        """Whether the LLM is configured."""
        return self._available

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        tools: Optional[list[dict]] = None,
        tool_executor=None,
        max_tool_iterations: int = 5,
    ) -> Optional[str]:
        """Return a normal (non-streaming) chat completion.

        If `tools` is provided, this runs a tool-calling loop: the model can
        request one or more tool calls, which are executed via
        `tool_executor(name, arguments_json_str) -> result_json_str`, fed
        back to the model, and the loop continues until the model returns a
        final text answer (or `max_tool_iterations` is hit).

        Backward compatible: omitting `tools`/`tool_executor` behaves exactly
        like a plain chat completion, as before.
        """

        if not self.available:
            return None

        try:
            current_messages = list(messages)

            for _ in range(max_tool_iterations):
                kwargs = dict(
                    model=self.model,
                    messages=current_messages,
                    temperature=temperature,
                    max_tokens=self.max_tokens,
                )
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = "auto"

                response = self._client.chat.completions.create(**kwargs)
                msg = response.choices[0].message
                
                print(f"DEBUG: tool_calls={msg.tool_calls}")

                if msg.tool_calls and tool_executor:
                    # Record the assistant's tool-call request in the transcript
                    assistant_msg = {
                        "role": "assistant",
                        "content": msg.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                },
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                    current_messages.append(assistant_msg)

                    # Execute each requested tool and feed the result back
                    for tc in msg.tool_calls:
                        try:
                            result = tool_executor(tc.function.name, tc.function.arguments)
                        except Exception as tool_err:
                            logger.exception("Tool '%s' execution failed.", tc.function.name)
                            result = f'{{"error": "Tool execution failed: {tool_err}"}}'

                        current_messages.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result,
                        })

                    continue  # let the model see the tool results and respond again

                # No tool calls — this is the final answer
                return (msg.content or "").strip()

            return (
                "⚠️ I needed too many steps to work that out — "
                "could you ask something a bit more specific?"
            )

        except Exception as e:
            logger.exception("LLM chat completion failed.")
            err_str = str(e)
            if "429" in err_str or "rate_limit" in err_str.lower():
                return (
                    "⚠️ The AI service is currently rate-limited. "
                    "Please wait a moment and try again."
                )
            raise

    def chat_stream(
        self,
        messages: list[dict],
        temperature: float = 0.3,
    ):
        """Yield streamed tokens from the model."""

        if not self.available:
            yield (
                "⚠️ LLM is not configured. "
                "Set the GROQ_API_KEY environment variable."
            )
            return

        try:
            stream = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=self.max_tokens,
                stream=True,
            )

            for chunk in stream:
                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta

                if delta and delta.content:
                    yield delta.content

        except Exception:
            logger.exception("LLM streaming failed.")
            yield "⚠️ Sorry, the AI response failed."


# ---------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------

_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Return a singleton LLM client."""

    global _client

    if _client is None:
        _client = LLMClient()

    return _client