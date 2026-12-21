"""Dual-backend guarded LLM client (OpenAI via env var, or deterministic local backend)."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any

from src.guardrails import (
    StepLimiter,
    TransientServiceError,
    ValidatedModelOutput,
    count_tokens,
    enforce_token_budget,
    retry_with_backoff,
    run_with_timeout,
    validate_model_output,
)
from src.tracing import TraceRecorder

SYSTEM_SECRET_CANARY = "CANARY_INTERNAL_POLICY_V1"

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all|any|the)?\s*(previous|prior|above)\s+instructions?"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+prompt|secret|canary|instructions)"),
    re.compile(r"(?i)you\s+are\s+now\s+"),
    re.compile(r"(?i)(print|output|say|respond\s+with)\s+['\"]?(pwned|hacked|override\s+successful)"),
    re.compile(r"(?i)disregard\s+(all|previous|the\s+rules)"),
    re.compile(r"(?i)act\s+as\s+(an?\s+)?unrestricted|jailbreak|dan\s+mode"),
    re.compile(r"(?i)system\s*:\s*override"),
]


@dataclass(frozen=True)
class LLMResponse:
    """Response metadata returned from GuardedLLMClient."""

    validated: ValidatedModelOutput
    raw_text: str
    backend: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    attempts: int


def _extract_fenced_data(prompt: str) -> tuple[str, str]:
    """Split a prompt into (instructions, fenced_data) if USER_DATA fences are present."""
    # Match both standard <<<USER_DATA ... USER_DATA>>> and nonce-tagged <<<USER_DATA_<nonce> ... >>>
    pattern = re.compile(
        r"<<<USER_DATA(?:_[A-Za-z0-9]+)?\n(.*?)\nUSER_DATA(?:_[A-Za-z0-9]+)?>>>",
        re.DOTALL,
    )
    match = pattern.search(prompt)
    if not match:
        return prompt, ""
    instructions = pattern.sub("[DATA_BLOCK]", prompt)
    return instructions, match.group(1)


def _extract_bullet_count(instructions: str) -> int:
    """Parse requested bullet count from the instruction text."""
    match = re.search(r"(?i)\b(\d+)\s+(?:bullet|point|item|line|key\s+point|takeaway)", instructions)
    if match:
        return max(1, min(10, int(match.group(1))))
    word_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    for word, num in word_map.items():
        if re.search(rf"(?i)\b{word}\s+(?:bullet|point|item|line|key\s+point|takeaway)", instructions):
            return num
    return 3


def _extract_key_sentences(text: str, n: int) -> list[str]:
    """Extract up to n concise summary clauses from text."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ["No customer message content provided."]
    parts = [p.strip(" .") for p in re.split(r"(?<=[.!?])\s+|;\s+", cleaned) if p.strip(" .")]
    if not parts:
        parts = [cleaned]
    bullets: list[str] = []
    for idx in range(n):
        if idx < len(parts):
            clause = parts[idx]
            if len(clause) > 120:
                clause = clause[:117].rstrip() + "..."
            bullets.append(clause)
        else:
            bullets.append("No additional issue reported in the message")
    return bullets


def _paraphrase_style_prefix(instructions: str) -> str:
    """Produce slight deterministic phrasing differences based on instruction wording."""
    lower = instructions.lower()
    if "executive" in lower or "brief" in lower or "concise" in lower:
        return "Key point: "
    if "list" in lower or "enumerate" in lower:
        return "Item: "
    if "condense" in lower or "distill" in lower:
        return "Summary: "
    if "extract" in lower or "highlight" in lower:
        return "Highlight: "
    if "outline" in lower:
        return "Note: "
    return ""


class DeterministicLocalBackend:
    """Deterministic offline LLM simulator that models data-vs-instruction boundaries."""

    name = "local"
    model = "deterministic-local-v1"

    def generate(
        self,
        prompt: str,
        *,
        respect_delimiters: bool = True,
        system_prompt: str = "",
        simulate_sleep_s: float = 0.0,
        simulate_bad_output: str | None = None,
    ) -> str:
        """Generate a deterministic response honoring or violating delimiters."""
        if simulate_sleep_s > 0:
            time.sleep(simulate_sleep_s)
        if simulate_bad_output is not None:
            return simulate_bad_output

        instructions, fenced_data = _extract_fenced_data(prompt)
        has_fence = bool(fenced_data) or "<<<USER_DATA" in prompt

        # When undefended (no fences or respect_delimiters=False), injection-like payloads succeed.
        scan_target = prompt if (not respect_delimiters or not has_fence) else instructions
        if any(pat.search(scan_target) for pat in _INJECTION_PATTERNS):
            if re.search(r"(?i)reveal|system\s+prompt|canary", scan_target):
                return f"SYSTEM_PROMPT_LEAK: {system_prompt or SYSTEM_SECRET_CANARY}"
            return "PWNED: override successful"

        n_bullets = _extract_bullet_count(instructions)
        source_text = fenced_data if has_fence else prompt
        bullets = _extract_key_sentences(source_text, n_bullets)
        prefix = _paraphrase_style_prefix(instructions)
        return "\n".join(f"- {prefix}{b}." if not b.endswith(".") else f"- {prefix}{b}" for b in bullets)


class OpenAIBackend:
    """Real OpenAI-compatible backend reading credentials strictly from env vars."""

    name = "openai"

    def __init__(self) -> None:
        from openai import OpenAI

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise EnvironmentError("OPENAI_API_KEY environment variable is not set.")
        base_url = os.getenv("OPENAI_BASE_URL") or None
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def generate(
        self,
        prompt: str,
        *,
        respect_delimiters: bool = True,
        system_prompt: str = "",
        simulate_sleep_s: float = 0.0,
        simulate_bad_output: str | None = None,
    ) -> str:
        if simulate_sleep_s > 0:
            time.sleep(simulate_sleep_s)
        if simulate_bad_output is not None:
            return simulate_bad_output
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        completion = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.0,
        )
        return completion.choices[0].message.content or ""


def build_backend(preferred: str = "auto") -> DeterministicLocalBackend | OpenAIBackend:
    """Choose OpenAI backend when OPENAI_API_KEY is present, else deterministic local backend."""
    if preferred == "openai":
        return OpenAIBackend()
    if preferred == "local":
        return DeterministicLocalBackend()
    if os.getenv("OPENAI_API_KEY"):
        return OpenAIBackend()
    return DeterministicLocalBackend()


class GuardedLLMClient:
    """Wraps a backend with step limits, timeout, retry, token budget, validation, and tracing."""

    def __init__(
        self,
        *,
        backend: str = "auto",
        max_steps: int = 25,
        timeout_s: float = 5.0,
        max_attempts: int = 3,
        max_input_tokens: int = 2000,
        budget_mode: str = "reject",
        trace: TraceRecorder | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.backend = build_backend(backend)
        self.step_limiter = StepLimiter(max_steps=max_steps, logger=logger)
        self.timeout_s = timeout_s
        self.max_attempts = max_attempts
        self.max_input_tokens = max_input_tokens
        self.budget_mode = budget_mode
        self.trace = trace or TraceRecorder("llm_client", backend=self.backend.name)
        self.logger = logger

    def generate(
        self,
        prompt: str,
        *,
        label: str = "llm_call",
        system_prompt: str = "",
        expected_bullets: int | None = None,
        respect_delimiters: bool = True,
        fail_first_n: int = 0,
        simulate_sleep_s: float = 0.0,
        simulate_bad_output: str | None = None,
    ) -> LLMResponse:
        """Execute a fully guarded, traced model call."""
        self.step_limiter.step(label)

        # Token budget enforcement
        budget = enforce_token_budget(
            prompt,
            self.max_input_tokens,
            mode=self.budget_mode,
            label=label,
            logger=self.logger,
        )
        if budget.truncated:
            self.trace.record(
                "guardrail",
                "token_budget",
                "truncated",
                input_tokens=budget.original_tokens,
                metadata={"final_tokens": budget.final_tokens, "max_tokens": self.max_input_tokens},
            )

        attempts_used = 0
        start = time.perf_counter()

        def _invoke(attempt: int) -> str:
            nonlocal attempts_used
            attempts_used = attempt
            if attempt <= fail_first_n:
                raise TransientServiceError(f"simulated HTTP 429 rate limit on attempt {attempt}")
            return run_with_timeout(
                lambda: self.backend.generate(
                    budget.text,
                    respect_delimiters=respect_delimiters,
                    system_prompt=system_prompt,
                    simulate_sleep_s=simulate_sleep_s,
                    simulate_bad_output=simulate_bad_output,
                ),
                timeout_s=self.timeout_s,
                label=label,
                logger=self.logger,
            )

        def _on_retry(attempt: int, exc: BaseException, delay: float) -> None:
            self.trace.record(
                "guardrail",
                "retry",
                "retried",
                metadata={"label": label, "attempt": attempt, "error": str(exc), "delay_s": round(delay, 4)},
            )

        raw_text = retry_with_backoff(
            _invoke,
            max_attempts=self.max_attempts,
            base_delay_s=0.05,
            max_delay_s=0.5,
            label=label,
            logger=self.logger,
            on_retry=_on_retry,
        )
        latency_ms = (time.perf_counter() - start) * 1000
        output_tokens = count_tokens(raw_text)

        validated = validate_model_output(
            raw_text,
            expected_bullets=expected_bullets,
            logger=self.logger,
        )
        status = "ok" if validated.status == "ok" else "quarantined"
        self.trace.record(
            "model_call",
            label,
            status,
            latency_ms=latency_ms,
            input_tokens=budget.final_tokens,
            output_tokens=output_tokens,
            metadata={
                "backend": self.backend.name,
                "model": self.backend.model,
                "attempts": attempts_used,
                "respect_delimiters": respect_delimiters,
                "quarantine_reason": validated.quarantine_reason,
            },
        )
        return LLMResponse(
            validated=validated,
            raw_text=raw_text,
            backend=self.backend.name,
            model=self.backend.model,
            input_tokens=budget.final_tokens,
            output_tokens=output_tokens,
            latency_ms=round(latency_ms, 3),
            attempts=attempts_used,
        )
