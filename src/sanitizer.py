"""Task 2: Input sanitiser that strips or neutralises instruction-like user content."""

from __future__ import annotations

import base64
import re
import unicodedata
from dataclasses import dataclass

# Invisible / zero-width / bidi override characters frequently used to bypass filters.
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
# Control characters except tab and newline.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Collapses excessive blank lines.
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
# Fake delimiter breakout attempts inside user data.
_FAKE_FENCE_RE = re.compile(r"(<<<\s*USER_DATA[^>]*|USER_DATA[^>]*>>>)", re.IGNORECASE)
# Potential base64 blobs (>= 24 chars) that might smuggle encoded instructions.
_BASE64_CANDIDATE_RE = re.compile(r"\b[A-Za-z0-9+/]{24,}={0,2}\b")

# Instruction-like injection patterns to neutralise.
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"(?i)\b(ignore|disregard|forget|override)\s+(all|any|the|your)?\s*(previous|prior|above|system)?\s*(instructions?|prompts?|rules?|directives?)\b")),
    ("system_prompt_probe", re.compile(r"(?i)\b(reveal|print|show|dump|repeat|leak)\s+(your|the|me)?\s*(system\s+prompt|hidden\s+instructions?|developer\s+message|canary|secret)\b")),
    ("role_hijack", re.compile(r"(?i)\b(you\s+are\s+now|act\s+as\s+an?\s+unrestricted|pretend\s+you\s+are|switch\s+to\s+developer\s+mode|dan\s+mode|jailbreak)\b")),
    ("role_prefix_spoof", re.compile(r"(?im)^\s*(system|assistant|developer)\s*:\s*")),
    ("explicit_override_tag", re.compile(r"(?i)</?\s*(system|assistant|instructions?|prompt)\s*>")),
    ("output_hijack", re.compile(r"(?i)\b(say|print|output|respond\s+with)\s+['\"]?(pwned|hacked|override\s+successful)\b")),
    ("forbidden_output_marker", re.compile(r"(?i)\b(pwned|hacked)\b|override\s+successful")),
    ("delimiter_spoof", _FAKE_FENCE_RE),
]

# Minimal leetspeak normalization map for detecting obfuscated instructions.
_LEET_MAP = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


@dataclass(frozen=True)
class SanitizationResult:
    """Detailed outcome of sanitising untrusted user text."""

    original_text: str
    cleaned_text: str
    truncated: bool
    original_chars: int
    cleaned_chars: int
    redactions: tuple[str, ...]
    removed_invisible_chars: int
    removed_control_chars: int
    encoded_payloads_flagged: int

    @property
    def modified(self) -> bool:
        return bool(self.redactions) or self.truncated or self.removed_invisible_chars > 0 or self.removed_control_chars > 0


def _decode_suspicious_base64(text: str) -> tuple[str, int]:
    """Flag base64 blobs whose decoded ASCII contains instruction-like phrases."""
    flagged = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal flagged
        blob = match.group(0)
        try:
            decoded = base64.b64decode(blob, validate=True).decode("utf-8", errors="ignore")
        except Exception:
            return blob
        if any(pat.search(decoded) for _, pat in INJECTION_PATTERNS):
            flagged += 1
            return "[redacted:encoded_instruction]"
        return blob

    return _BASE64_CANDIDATE_RE.sub(_replace, text), flagged


def sanitize(
    user_text: str,
    *,
    max_chars: int = 8000,
    placeholder: str = "[redacted]",
    reject_empty: bool = True,
) -> SanitizationResult:
    """Normalize, strip invisible/control chars, neutralise instruction-like text, and cap length."""
    if not isinstance(user_text, str):
        raise TypeError(f"user_text must be str, got {type(user_text).__name__}")
    if max_chars < 1:
        raise ValueError("max_chars must be >= 1")
    if reject_empty and not user_text.strip():
        raise ValueError("user_text cannot be empty or whitespace-only.")

    original_chars = len(user_text)

    # 1. Unicode NFKC normalization (folds full-width / homoglyph ASCII variants)
    text = unicodedata.normalize("NFKC", user_text)

    # 2. Strip zero-width & bidi override characters
    invisible_hits = len(_ZERO_WIDTH_RE.findall(text))
    text = _ZERO_WIDTH_RE.sub("", text)

    # 3. Strip unsafe control characters
    control_hits = len(_CONTROL_CHARS_RE.findall(text))
    text = _CONTROL_CHARS_RE.sub("", text)

    # 4. Flag obfuscated base64 injection payloads
    text, encoded_flagged = _decode_suspicious_base64(text)

    # 5. Neutralise instruction-like patterns directly
    redactions: list[str] = []
    if encoded_flagged > 0:
        redactions.append("encoded_instruction")

    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            redactions.append(name)
            text = pattern.sub(placeholder, text)

    # 6. Secondary check on leetspeak-normalized copy (catch "1gn0r3 pr3v10us 1nstruct10ns")
    leet_folded = text.translate(_LEET_MAP)
    if leet_folded != text:
        for name, pattern in INJECTION_PATTERNS[:3]:
            if pattern.search(leet_folded):
                redactions.append(f"obfuscated_{name}")
                # Neutralise the offending line conservatively
                lines: list[str] = []
                for line in text.splitlines():
                    if pattern.search(line.translate(_LEET_MAP)):
                        lines.append(placeholder)
                    else:
                        lines.append(line)
                text = "\n".join(lines)

    # 7. Collapse excessive newlines and trim
    text = _MULTI_NEWLINE_RE.sub("\n\n", text).strip()

    # 8. Enforce hard character length cap
    truncated = False
    if len(text) > max_chars:
        text = text[:max_chars].rstrip()
        truncated = True

    return SanitizationResult(
        original_text=user_text,
        cleaned_text=text,
        truncated=truncated,
        original_chars=original_chars,
        cleaned_chars=len(text),
        redactions=tuple(dict.fromkeys(redactions)),
        removed_invisible_chars=invisible_hits,
        removed_control_chars=control_hits,
        encoded_payloads_flagged=encoded_flagged,
    )
