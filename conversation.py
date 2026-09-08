"""Multi-turn conversation memory for the RAG query flow.

This is the same idea as chatbot.py's ChatBot class (keep a running
history, trim it once it exceeds a token budget so the oldest turns drop
off first) — but adapted for this project:

  1. It uses Anthropic's own token counter instead of tiktoken. tiktoken
     counts tokens the way OpenAI's models see text; Claude tokenizes
     differently, and the gap is bigger for Arabic than English, so
     budgeting against the wrong tokenizer would silently over- or
     under-trim.
  2. It's stateless between calls, because each RAG query is a fresh
     Inngest function run, not a long-lived object like Streamlit's
     st.session_state.bot. The caller (Streamlit, CLI, whatever UI) is
     responsible for holding the trimmed history and passing it back in
     on the next call — this class just does the trimming and formatting.
"""

import anthropic


class ConversationMemory:
    def __init__(self, client: anthropic.Anthropic, model: str, token_budget: int = 4000):
        self.client = client
        self.model = model
        self.token_budget = token_budget
        self.turns: list[dict] = []  # [{"role": "user"|"assistant", "content": str}, ...]

    @classmethod
    def from_history(
        cls,
        client: anthropic.Anthropic,
        model: str,
        history: list[dict],
        token_budget: int = 4000,
    ) -> "ConversationMemory":
        memory = cls(client, model, token_budget)
        # defensively drop anything malformed rather than fail the request
        memory.turns = [
            {"role": t["role"], "content": t["content"]}
            for t in history
            if t.get("role") in ("user", "assistant") and t.get("content")
        ]
        memory._enforce_budget()
        return memory

    def _count_tokens(self, turns: list[dict]) -> int:
        if not turns:
            return 0
        try:
            result = self.client.messages.count_tokens(model=self.model, messages=turns)
            return result.input_tokens
        except Exception:
            # Fallback if the installed SDK/model doesn't support the
            # count_tokens endpoint: ~4 characters per token is rough but
            # keeps trimming working rather than breaking the request.
            return sum(len(t["content"]) for t in turns) // 4

    def _enforce_budget(self) -> None:
        while self.turns and self._count_tokens(self.turns) > self.token_budget:
            self.turns.pop(0)
            # drop in user/assistant pairs so history doesn't start
            # mid-answer with a dangling assistant turn
            if self.turns and self.turns[0]["role"] == "assistant":
                self.turns.pop(0)

    def add_turn(self, role: str, content: str) -> None:
        self.turns.append({"role": role, "content": content})
        self._enforce_budget()

    def as_messages(self) -> list[dict]:
        return list(self.turns)
