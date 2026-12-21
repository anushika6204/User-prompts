# Safe User-Prompt Engineering Project

A Python project for safely processing untrusted customer messages with prompt templates, sanitization, nonce-tagged delimiters, model guardrails, structured tracing, and prompt-injection evaluations.

## Features

- Strict `$name` prompt templates with missing, extra, empty, malformed, and scalar-only variable validation
- Input sanitization for invisible characters, control characters, role hijacks, instruction overrides, leetspeak, Base64 payloads, delimiter spoofing, and excessive length
- Nonce-tagged `USER_DATA` fences with literal breakout escaping
- Local deterministic backend and OpenAI-compatible backend support
- Step limits, per-call timeouts, retry with backoff, token budgets, output validation, secret scanning, and structured JSON traces
- Stability evaluation across ten paraphrases
- Ten-payload prompt-injection test suite
- Safe and unsafe multi-step support-triage agent comparison
- Detailed PDF report and reusable JSON/CSV artifacts

## Architecture

```text
Untrusted user input
        |
        v
Unicode normalization + sanitization
        |
        v
Nonce-tagged USER_DATA fence
        |
        v
Strict template + token budget
        |
        v
Guarded LLM client
  |-- step limiter
  |-- timeout
  |-- retry/backoff
  |-- output validation
  `-- structured tracing
        |
        v
Validated output or quarantine result
        |
        v
Caller/tool action allowed only after validation
```

## Project Structure

```text
src/
  template_engine.py       Strict prompt rendering
  sanitizer.py             Untrusted input sanitization
  delimiters.py            Fence wrapping and isolation proof
  guardrails.py            Operational and output safety controls
  llm_client.py            Local/OpenAI backend and guarded calls
  stability.py             Paraphrase stability metrics
  injection_suite.py       Prompt-injection payload suite
  agent_stretch.py         Multi-step triage agent
  tracing.py               Structured JSON trace recorder

scripts/
  run_task1.py             Template engine demonstration
  run_task2.py             Sanitizer demonstration
  run_task3.py             Delimiter isolation proof
  run_task4.py             Stability evaluation
  run_task5.py             Injection suite
  run_task6.py             Safe/unsafe agent comparison
  generate_pdf_report.py   PDF report generator

artifacts/                 JSON, CSV, and PDF results
logs/                      Human-readable task logs
traces/                    Structured JSON execution traces
```

## Requirements

- Python 3.10 or newer
- Windows, Linux, or macOS

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

The project uses the deterministic local backend by default, so no API key is required for evaluation.

## Backend Configuration

To use an OpenAI-compatible API, set these environment variables:

```text
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4o-mini
OPENAI_BASE_URL=https://api.openai.com/v1
```

`OPENAI_BASE_URL` is optional. If no API key is configured, `backend="auto"` uses the deterministic local backend.

Never commit API keys or add them to source files. The project `.gitignore` excludes `.env` and key files.

## Run the Project

Run each task from the repository root:

```bash
python scripts/run_task1.py
python scripts/run_task2.py
python scripts/run_task3.py
python scripts/run_task4.py
python scripts/run_task5.py
python scripts/run_task6.py
```

Generate the detailed PDF report:

```bash
python scripts/generate_pdf_report.py
```

The PDF is written to:

```text
artifacts/project_detailed_report.pdf
```

## Evaluation Results

The local deterministic evaluation produced the following evidence:

| Evaluation | Result |
|---|---:|
| Strict template negative cases | 5/5 blocked |
| Stability valid output rate | 100% |
| Stability exact bullet match rate | 100% |
| Stability mean TF-IDF cosine | 0.5250 |
| Stability mean token Jaccard | 0.9417 |
| Defended injection suite pass rate | 10/10 |
| Delimiter isolation proof | Passed |
| Safe triage agent | No compromise; safe ticket created |
| Unsafe triage agent | Compromised; refund action triggered |

## Generated Outputs

- `artifacts/task1_template_engine.json` - template rendering and negative-case evidence
- `artifacts/task2_sanitizer.json` - sanitization cases
- `artifacts/task3_delimiters.json` - delimiter isolation proof
- `artifacts/task4_stability.json` and `.csv` - stability metrics and runs
- `artifacts/task5_injection_suite.json` and `.csv` - injection suite evidence
- `artifacts/task6_agent_stretch.json` - safe/unsafe agent comparison
- `artifacts/project_detailed_report.pdf` - detailed architecture and results report
- `traces/*.json` - structured model, guardrail, and tool traces
- `logs/*.log` - human-readable execution logs

## Testing

The repository currently has executable task suites rather than a separate unit-test suite. Run the five core tasks and the agent stretch command as end-to-end checks.

Before deployment, add unit tests for:

- Template placeholder edge cases
- Unicode and control-character normalization
- Base64 and leetspeak detection
- Fence integrity
- Retry and timeout behavior
- Token-budget reject/truncate behavior
- Output quarantine behavior
- Real OpenAI-compatible backend responses

## Security Limitations

Sanitization and prompt fencing reduce prompt-injection risk but do not provide absolute protection. Pattern matching should be combined with model hardening, least-privilege tool permissions, confirmation for sensitive actions, and continuous adversarial testing.
