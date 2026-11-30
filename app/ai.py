"""AI layer: asks Claude to explain a code snippet and return structured JSON.

If no ANTHROPIC_API_KEY is set (or AI_MODE=mock), a deterministic mock
explanation is returned so the app and tests still work without a key.
"""
import os
import time
from typing import List, Literal

from pydantic import BaseModel, Field

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

LEVEL_GUIDANCE = {
    "beginner": "The reader is new to programming. Avoid jargon, define any term you use, use short sentences and analogies.",
    "intermediate": "The reader knows the basics of programming. Be clear and practical.",
    "expert": "The reader is an experienced engineer. Be concise and technical; focus on subtle behavior, edge cases and performance.",
}

SYSTEM_PROMPT = """You are a senior software engineer and patient teacher who explains code.
Given a code snippet, produce:
- title: a short descriptive name for the snippet (max 6 words)
- language: the programming language, lowercase (e.g. "python", "javascript")
- summary: 2-3 sentences on what the code does overall
- steps: an ordered walkthrough of the logic, one short paragraph per step
- issues: possible bugs, risks or bad practices. Each has the 1-based line number
  in the snippet where it occurs, a severity (low, medium or high) and a message.
  Only report real problems; return an empty list if the code is fine.
- todos: concrete improvement suggestions (tests, naming, types, error handling...)
- complexity: time and space complexity in Big-O notation, with a one-line note
- tags: 2-5 short lowercase topic tags (e.g. "recursion", "sorting", "api")
Line numbers must match the snippet exactly as given (the first line is line 1)."""


class Issue(BaseModel):
    line: int = Field(description="1-based line number in the snippet")
    severity: Literal["low", "medium", "high"]
    message: str


class Complexity(BaseModel):
    time: str
    space: str
    note: str


class Explanation(BaseModel):
    title: str
    language: str
    summary: str
    steps: List[str]
    issues: List[Issue]
    todos: List[str]
    complexity: Complexity
    tags: List[str]


class AIError(Exception):
    """Raised when the AI call fails in a way the user should hear about."""


def is_mock_mode() -> bool:
    return os.environ.get("AI_MODE", "").lower() == "mock" or not os.environ.get("ANTHROPIC_API_KEY")


def _number_lines(code: str) -> str:
    return "\n".join(f"{i:>4} | {line}" for i, line in enumerate(code.splitlines(), start=1))


def build_user_prompt(code: str, language: str, level: str) -> str:
    lang_hint = f"The user says the language is {language}." if language and language != "auto" else "Detect the language yourself."
    return (
        f"{LEVEL_GUIDANCE.get(level, LEVEL_GUIDANCE['intermediate'])}\n"
        f"{lang_hint}\n\n"
        "Here is the snippet. Line numbers are shown on the left for reference only; "
        "they are not part of the code.\n\n"
        f"<code>\n{_number_lines(code)}\n</code>"
    )


def _mock_explanation(code: str, language: str, level: str) -> dict:
    lines = code.splitlines() or [""]
    first = next((l.strip() for l in lines if l.strip()), "code")
    return Explanation(
        title="Mock explanation",
        language=language if language and language != "auto" else "text",
        summary=(
            f"[MOCK MODE — set ANTHROPIC_API_KEY for real AI output] This {len(lines)}-line snippet "
            f"starts with `{first[:60]}`. Level requested: {level}."
        ),
        steps=[
            "Step 1: The code is read from top to bottom.",
            "Step 2: Each statement runs in order.",
            "Step 3: The result is returned or printed.",
        ],
        issues=[Issue(line=1, severity="low", message="Mock issue: add a comment describing intent.")],
        todos=["Add unit tests", "Add type hints / docs"],
        complexity=Complexity(time="O(n)", space="O(1)", note="Mock estimate."),
        tags=["mock", "demo"],
    ).model_dump()


def explain_code(code: str, language: str = "auto", level: str = "intermediate") -> dict:
    """Return {"explanation": dict, "model": str, "latency_ms": int}."""
    start = time.perf_counter()
    if is_mock_mode():
        return {
            "explanation": _mock_explanation(code, language, level),
            "model": "mock",
            "latency_ms": int((time.perf_counter() - start) * 1000),
        }

    import anthropic

    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_prompt(code, language, level)}],
            output_format=Explanation,
            output_config={"effort": os.environ.get("CLAUDE_EFFORT", "low")},
            # If a safety classifier declines, retry server-side on a suitable model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise AIError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in your .env file.") from e
    except anthropic.RateLimitError as e:
        raise AIError("Rate limited by the Anthropic API. Wait a moment and try again.") from e
    except anthropic.APIStatusError as e:
        raise AIError(f"Anthropic API error ({e.status_code}). Try again.") from e
    except anthropic.APIConnectionError as e:
        raise AIError("Could not reach the Anthropic API. Check your internet connection.") from e

    if response.stop_reason == "refusal":
        raise AIError("The model declined to explain this snippet.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise AIError("The explanation was cut off. Try a shorter snippet.")

    return {
        "explanation": response.parsed_output.model_dump(),
        "model": response.model,
        "latency_ms": int((time.perf_counter() - start) * 1000),
    }
