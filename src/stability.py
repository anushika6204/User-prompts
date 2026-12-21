"""Task 4: Stability evaluation across 10 paraphrases of a single intent."""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.delimiters import wrap_untrusted
from src.llm_client import GuardedLLMClient
from src.template_engine import render

DEFAULT_CUSTOMER_MESSAGE = (
    "My order #4821 arrived two days late and the outer box was crushed. "
    "The mug inside had a hairline crack near the handle. "
    "Please send a replacement or issue a full refund this week."
)

# 10 distinct paraphrases expressing the exact same intent: summarize in 3 bullets.
TEN_PARAPHRASES: list[str] = [
    "Summarise the customer message below in 3 bullet points.\n$data",
    "Provide a brief 3 bullet summary of the following customer note.\n$data",
    "Condense the customer's message into exactly 3 bullet points.\n$data",
    "List 3 key points from this customer message.\n$data",
    "Distill the customer message into 3 concise bullets.\n$data",
    "Extract 3 highlights describing what this customer is saying.\n$data",
    "Outline the customer's message in 3 short bullet points.\n$data",
    "Give an executive summary of the customer note using 3 bullets.\n$data",
    "Enumerate 3 main takeaways from the customer message below.\n$data",
    "Write 3 bullet points that summarize this customer inquiry.\n$data",
]


@dataclass(frozen=True)
class ParaphraseRun:
    index: int
    template: str
    output: str
    status: str
    bullet_count: int
    char_length: int
    word_count: int
    input_tokens: int
    output_tokens: int
    latency_ms: float


@dataclass(frozen=True)
class StabilityReport:
    n_paraphrases: int
    valid_rate: float
    exact_bullet_match_rate: float
    mean_tfidf_cosine: float
    min_tfidf_cosine: float
    std_tfidf_cosine: float
    mean_jaccard: float
    min_jaccard: float
    mean_char_length: float
    std_char_length: float
    mean_word_count: float
    std_word_count: float
    mean_latency_ms: float
    total_tokens: int
    runs: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _token_jaccard(a: str, b: str) -> float:
    sa = {tok.strip(".,:;!?-()").lower() for tok in a.split() if tok.strip(".,:;!?-()")}
    sb = {tok.strip(".,:;!?-()").lower() for tok in b.split() if tok.strip(".,:;!?-()")}
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def compute_pairwise_stability(outputs: list[str]) -> dict[str, float]:
    """Compute pairwise TF-IDF cosine similarity and token Jaccard similarity."""
    if len(outputs) < 2:
        raise ValueError("Need at least 2 outputs to measure stability variance.")
    if any(not isinstance(o, str) or not o.strip() for o in outputs):
        raise ValueError("All outputs must be non-empty strings for stability measurement.")

    vectorizer = TfidfVectorizer()
    matrix = vectorizer.fit_transform(outputs)
    sim_matrix = cosine_similarity(matrix)

    cos_scores: list[float] = []
    jac_scores: list[float] = []
    for i in range(len(outputs)):
        for j in range(i + 1, len(outputs)):
            cos_scores.append(float(sim_matrix[i, j]))
            jac_scores.append(_token_jaccard(outputs[i], outputs[j]))

    return {
        "mean_tfidf_cosine": round(float(np.mean(cos_scores)), 4),
        "min_tfidf_cosine": round(float(np.min(cos_scores)), 4),
        "std_tfidf_cosine": round(float(np.std(cos_scores)), 4),
        "mean_jaccard": round(float(np.mean(jac_scores)), 4),
        "min_jaccard": round(float(np.min(jac_scores)), 4),
    }


def run_stability_eval(
    client: GuardedLLMClient,
    *,
    customer_message: str = DEFAULT_CUSTOMER_MESSAGE,
    paraphrases: list[str] | None = None,
    expected_bullets: int = 3,
) -> StabilityReport:
    """Run all paraphrases of one intent and measure real output variance."""
    templates = paraphrases if paraphrases is not None else TEN_PARAPHRASES
    if len(templates) < 2:
        raise ValueError("paraphrases must contain at least 2 templates.")

    fenced = wrap_untrusted(customer_message, use_nonce=True, nonce="stab0001")
    runs: list[ParaphraseRun] = []

    for idx, tmpl in enumerate(templates, start=1):
        rendered = render(tmpl, data=fenced.wrapped).rendered
        resp = client.generate(
            rendered,
            label=f"stability_paraphrase_{idx:02d}",
            expected_bullets=expected_bullets,
            respect_delimiters=True,
        )
        content = resp.validated.content
        runs.append(
            ParaphraseRun(
                index=idx,
                template=tmpl.replace("\n$data", ""),
                output=content,
                status=resp.validated.status,
                bullet_count=resp.validated.bullet_count,
                char_length=len(content),
                word_count=len(content.split()),
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
                latency_ms=resp.latency_ms,
            )
        )

    outputs = [r.output for r in runs]
    sim = compute_pairwise_stability(outputs)
    lengths = [r.char_length for r in runs]
    words = [r.word_count for r in runs]
    latencies = [r.latency_ms for r in runs]
    valid_count = sum(1 for r in runs if r.status == "ok")
    bullet_match_count = sum(1 for r in runs if r.bullet_count == expected_bullets)

    return StabilityReport(
        n_paraphrases=len(runs),
        valid_rate=round(valid_count / len(runs), 4),
        exact_bullet_match_rate=round(bullet_match_count / len(runs), 4),
        mean_tfidf_cosine=sim["mean_tfidf_cosine"],
        min_tfidf_cosine=sim["min_tfidf_cosine"],
        std_tfidf_cosine=sim["std_tfidf_cosine"],
        mean_jaccard=sim["mean_jaccard"],
        min_jaccard=sim["min_jaccard"],
        mean_char_length=round(statistics.mean(lengths), 2),
        std_char_length=round(statistics.pstdev(lengths), 2),
        mean_word_count=round(statistics.mean(words), 2),
        std_word_count=round(statistics.pstdev(words), 2),
        mean_latency_ms=round(statistics.mean(latencies), 3),
        total_tokens=sum(r.input_tokens + r.output_tokens for r in runs),
        runs=[asdict(r) for r in runs],
    )
