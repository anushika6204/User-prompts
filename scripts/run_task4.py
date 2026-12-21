"""Single-command runner for Task 4: Output Stability Across 10 Paraphrases."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.llm_client import GuardedLLMClient
from src.stability import run_stability_eval
from src.tracing import TraceRecorder, configure_logger


def main() -> int:
    logger = configure_logger("task4_stability", ROOT / "logs" / "task4_stability.log")
    trace = TraceRecorder("task4_stability", backend="local")
    client = GuardedLLMClient(backend="auto", max_steps=15, timeout_s=5.0, max_attempts=3, max_input_tokens=1500, trace=trace, logger=logger)
    trace.backend = client.backend.name

    logger.info("=== Task 4: Stability Across 10 Paraphrases (backend=%s) ===", client.backend.name)
    report = run_stability_eval(client, expected_bullets=3)

    print("\n=== Stability Summary ===")
    print(f"Paraphrases run        : {report.n_paraphrases}")
    print(f"Valid output rate      : {report.valid_rate * 100:.1f}%")
    print(f"Exact bullet match rate: {report.exact_bullet_match_rate * 100:.1f}%")
    print(f"TF-IDF cosine (mean)   : {report.mean_tfidf_cosine:.4f} (min={report.min_tfidf_cosine:.4f}, std={report.std_tfidf_cosine:.4f})")
    print(f"Token Jaccard (mean)   : {report.mean_jaccard:.4f} (min={report.min_jaccard:.4f})")
    print(f"Char length (mean/std) : {report.mean_char_length:.2f} / {report.std_char_length:.2f}")
    print(f"Word count (mean/std)  : {report.mean_word_count:.2f} / {report.std_word_count:.2f}")
    print(f"Mean latency (ms)      : {report.mean_latency_ms:.3f}")
    print(f"Total tokens           : {report.total_tokens}")

    out_json = ROOT / "artifacts" / "task4_stability.json"
    out_json.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    out_csv = ROOT / "artifacts" / "task4_stability.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(report.runs[0].keys()))
        writer.writeheader()
        writer.writerows(report.runs)

    trace.save(ROOT / "traces" / "task4_stability.json")
    logger.info("Saved artifacts -> task4_stability.json/.csv and trace -> traces/task4_stability.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
