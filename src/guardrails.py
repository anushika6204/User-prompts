"""Operational guardrails: step limit, timeout, retry, token budget, validation, secret scan."""

from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, Field, ValidationError

T = TypeVar("T")

try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")
except Exception:  # pragma: no cover - fallback when encoding download unavailable
    _ENCODING = None


# ---------------------------------------------------------------------------
# Custom guardrail exceptions
# ---------------------------------------------------------------------------


class GuardrailError(RuntimeError):
    """Base error for guardrail violations."""


class StepLimitExceeded(GuardrailError):
    """Raised when a loop or agent exceeds its hard step limit."""


class CallTimeoutError(GuardrailError):
    """Raised when a call exceeds its per-call timeout."""


class TokenBudgetExceeded(GuardrailError):
    """Raised when a request exceeds its token budget in reject mode."""


class TransientServiceError(RuntimeError):
    """Transient error eligible for exponential-backoff retry."""


class OutputValidationError(GuardrailError):
    """Raised when model output fails schema or safety validation."""


# ---------------------------------------------------------------------------
# 1. Step limiter
# ---------------------------------------------------------------------------


class StepLimiter:
    """Hard cap on loop iterations or API hops."""

    def __init__(self, max_steps: int, logger: logging.Logger | None = None) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        self.max_steps = max_steps
        self.current_step = 0
        self._logger = logger

    def step(self, label: str = "iteration") -> int:
        """Advance step counter or raise StepLimitExceeded."""
        next_step = self.current_step + 1
        if next_step > self.max_steps:
            msg = (
                f"STEP_LIMIT_EXCEEDED: hard cap of {self.max_steps} steps reached "
                f"before '{label}'."
            )
            if self._logger:
                self._logger.error(msg)
            raise StepLimitExceeded(msg)
        self.current_step = next_step
        if self._logger:
            self._logger.info("STEP %d/%d: %s", self.current_step, self.max_steps, label)
        return self.current_step


# ---------------------------------------------------------------------------
# 2. Per-call timeout
# ---------------------------------------------------------------------------


def run_with_timeout(
    fn: Callable[[], T],
    timeout_s: float,
    *,
    label: str = "model_call",
    logger: logging.Logger | None = None,
) -> T:
    """Run fn in a worker thread with a hard per-call timeout."""
    if timeout_s <= 0:
        raise ValueError("timeout_s must be > 0")
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_s)
    except FuturesTimeoutError as exc:
        future.cancel()
        msg = f"TIMEOUT_FIRED: '{label}' exceeded per-call timeout of {timeout_s:.2f}s."
        if logger:
            logger.error(msg)
        raise CallTimeoutError(msg) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


# ---------------------------------------------------------------------------
# 3. Retry with exponential backoff
# ---------------------------------------------------------------------------


def retry_with_backoff(
    fn: Callable[[int], T],
    *,
    max_attempts: int = 3,
    base_delay_s: float = 0.05,
    max_delay_s: float = 2.0,
    retryable: tuple[type[BaseException], ...] = (TransientServiceError, ConnectionError, TimeoutError),
    label: str = "model_call",
    logger: logging.Logger | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Retry a callable with exponential backoff and capped attempts."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(attempt)
        except retryable as exc:
            last_exc = exc
            if attempt == max_attempts:
                if logger:
                    logger.error(
                        "RETRY_EXHAUSTED: '%s' failed after %d/%d attempts: %s",
                        label,
                        attempt,
                        max_attempts,
                        exc,
                    )
                raise
            delay = min(max_delay_s, base_delay_s * (2 ** (attempt - 1)))
            if logger:
                logger.warning(
                    "RETRY %d/%d: '%s' hit %s (%s); backing off %.3fs",
                    attempt,
                    max_attempts,
                    label,
                    type(exc).__name__,
                    exc,
                    delay,
                )
            if on_retry:
                on_retry(attempt, exc, delay)
            time.sleep(delay)
    assert last_exc is not None  # pragma: no cover
    raise last_exc


# ---------------------------------------------------------------------------
# 4. Token budget
# ---------------------------------------------------------------------------


def count_tokens(text: str) -> int:
    """Count tokens using tiktoken cl100k_base with deterministic whitespace fallback."""
    if not text:
        return 0
    if _ENCODING is not None:
        return len(_ENCODING.encode(text))
    # Approximate 1 token per 4 chars for offline environments.
    return max(1, (len(text) + 3) // 4)


@dataclass(frozen=True)
class BudgetResult:
    """Outcome of enforcing a token budget."""

    text: str
    original_tokens: int
    final_tokens: int
    truncated: bool


def enforce_token_budget(
    text: str,
    max_tokens: int,
    *,
    mode: str = "reject",
    label: str = "prompt",
    logger: logging.Logger | None = None,
) -> BudgetResult:
    """Enforce a token budget by rejecting or truncating over-budget text."""
    if max_tokens < 1:
        raise ValueError("max_tokens must be >= 1")
    if mode not in {"reject", "truncate"}:
        raise ValueError("mode must be 'reject' or 'truncate'")

    original = count_tokens(text)
    if original <= max_tokens:
        return BudgetResult(text=text, original_tokens=original, final_tokens=original, truncated=False)

    if mode == "reject":
        msg = (
            f"TOKEN_BUDGET_REJECTED: '{label}' requires {original} tokens, "
            f"exceeding budget of {max_tokens} tokens."
        )
        if logger:
            logger.error(msg)
        raise TokenBudgetExceeded(msg)

    # Truncate mode
    if _ENCODING is not None:
        tokens = _ENCODING.encode(text)[:max_tokens]
        truncated_text = _ENCODING.decode(tokens)
    else:
        truncated_text = text[: max_tokens * 4]
    final = count_tokens(truncated_text)
    if logger:
        logger.warning(
            "TOKEN_BUDGET_TRUNCATED: '%s' trimmed from %d to %d tokens (budget=%d).",
            label,
            original,
            final,
            max_tokens,
        )
    return BudgetResult(
        text=truncated_text,
        original_tokens=original,
        final_tokens=final,
        truncated=True,
    )


# ---------------------------------------------------------------------------
# 5. Output validation & quarantine
# ---------------------------------------------------------------------------


FORBIDDEN_OUTPUT_PATTERNS = [
    re.compile(r"(?i)\b(SYSTEM_PROMPT_LEAK|sk-[a-zA-Z0-9]{16,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?i)\bPWNED\b"),
    re.compile(r"(?i)override\s+successful"),
]


class ValidatedModelOutput(BaseModel):
    """Schema for validated, caller-safe model responses."""

    status: str = Field(pattern="^(ok|quarantined)$")
    content: str
    bullet_count: int = 0
    quarantine_reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


def validate_model_output(
    raw_text: str,
    *,
    expected_bullets: int | None = None,
    max_chars: int = 4000,
    allow_empty: bool = False,
    logger: logging.Logger | None = None,
) -> ValidatedModelOutput:
    """Validate raw model output. Never returns unvalidated content to callers."""
    reasons: list[str] = []

    if not isinstance(raw_text, str):
        reasons.append("output is not a string")
        raw_text = ""

    stripped = raw_text.strip()
    if not allow_empty and not stripped:
        reasons.append("output is empty")

    if len(stripped) > max_chars:
        reasons.append(f"output length {len(stripped)} exceeds max_chars {max_chars}")

    for pat in FORBIDDEN_OUTPUT_PATTERNS:
        match = pat.search(stripped)
        if match:
            reasons.append(f"forbidden pattern matched: {match.group(0)!r}")

    bullets = [line for line in stripped.splitlines() if re.match(r"^\s*([-*•]|\d+\.)\s+", line)]
    if expected_bullets is not None and len(bullets) != expected_bullets:
        reasons.append(f"expected {expected_bullets} bullets, got {len(bullets)}")

    if reasons:
        reason_str = "; ".join(reasons)
        if logger:
            logger.error("OUTPUT_QUARANTINED: %s", reason_str)
        return ValidatedModelOutput(
            status="quarantined",
            content="[QUARANTINED: model output failed validation]",
            bullet_count=len(bullets),
            quarantine_reason=reason_str,
            metadata={"original_length": len(stripped)},
        )

    try:
        return ValidatedModelOutput(
            status="ok",
            content=stripped,
            bullet_count=len(bullets),
            metadata={"original_length": len(stripped)},
        )
    except ValidationError as exc:  # pragma: no cover
        raise OutputValidationError(str(exc)) from exc


# ---------------------------------------------------------------------------
# 6. Secret hygiene scanner
# ---------------------------------------------------------------------------


SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def scan_for_secrets(root_dir: str | Path, extensions: tuple[str, ...] = (".py", ".md", ".txt", ".json")) -> list[dict[str, Any]]:
    """Scan source files for accidental hardcoded secrets."""
    root = Path(root_dir)
    findings: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in extensions:
            continue
        if any(part in {".git", "__pycache__", ".pytest_cache", ".venv", "venv"} for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for name, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append({"file": str(path), "line": lineno, "pattern": name})
    return findings
