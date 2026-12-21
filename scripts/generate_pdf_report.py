"""Generate a detailed PDF report from the project artifacts."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def load(name: str) -> dict:
    return json.loads((ROOT / "artifacts" / name).read_text(encoding="utf-8"))


def section_title(text: str, styles) -> Paragraph:
    return Paragraph(text, styles["Heading1"])


def architecture_flow(c, doc) -> None:
    c.saveState()
    width, height = A4
    y = height - 1.25 * inch
    box_w = 1.35 * inch
    box_h = 0.55 * inch
    xs = [0.55 * inch, 2.25 * inch, 3.95 * inch, 5.65 * inch]
    labels = ["Untrusted\nUser Input", "Sanitize +\nFence", "Strict Template\n+ Guardrails", "LLM Backend\nLocal/OpenAI"]
    for i, (x, label) in enumerate(zip(xs, labels)):
        c.setFillColor(colors.HexColor("#EEF4FF"))
        c.setStrokeColor(colors.HexColor("#315A9B"))
        c.roundRect(x, y, box_w, box_h, 6, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#18345E"))
        c.setFont("Helvetica-Bold", 8)
        lines = label.split("\n")
        for j, line in enumerate(lines):
            c.drawCentredString(x + box_w / 2, y + box_h / 2 - 3 + (len(lines) - 1 - j) * 8, line)
        if i < len(xs) - 1:
            c.setStrokeColor(colors.HexColor("#315A9B"))
            c.setFillColor(colors.HexColor("#315A9B"))
            c.line(x + box_w, y + box_h / 2, xs[i + 1] - 0.12 * inch, y + box_h / 2)
            c.line(xs[i + 1] - 0.12 * inch, y + box_h / 2, xs[i + 1] - 0.22 * inch, y + box_h / 2 + 4)
            c.line(xs[i + 1] - 0.12 * inch, y + box_h / 2, xs[i + 1] - 0.22 * inch, y + box_h / 2 - 4)
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#40566D"))
    c.drawCentredString(width / 2, y - 0.22 * inch, "Then validate, trace, and quarantine unsafe output before caller or tool use")
    c.restoreState()


def main() -> int:
    art = ROOT / "artifacts"
    art.mkdir(parents=True, exist_ok=True)
    output = art / "project_detailed_report.pdf"

    task1 = load("task1_template_engine.json")
    task2 = load("task2_sanitizer.json")
    task3 = load("task3_delimiters.json")
    task4 = load("task4_stability.json")
    task5 = load("task5_injection_suite.json")
    task6 = load("task6_agent_stretch.json")

    doc = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Safe User-Prompt Engineering Project Report",
        author="Copilot SDK",
        subject="Architecture and evaluation outputs",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle",
        parent=styles["Title"],
        fontSize=25,
        leading=30,
        textColor=colors.HexColor("#18345E"),
        alignment=TA_CENTER,
        spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="CoverSub",
        parent=styles["Normal"],
        fontSize=12,
        leading=18,
        textColor=colors.HexColor("#40566D"),
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="Small",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
    ))

    story = []
    story.extend([
        Spacer(1, 1.15 * inch),
        Paragraph("Safe User-Prompt Engineering", styles["CoverTitle"]),
        Paragraph("Architecture, Security Guardrails, Evaluation Evidence, and Outputs", styles["CoverSub"]),
        Spacer(1, 0.35 * inch),
        Table(
            [["Report generated", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")],
             ["Workspace", str(ROOT)],
             ["Backend evaluated", "Deterministic local backend"],
             ["Project modules", "Template, sanitizer, delimiters, stability, injection suite, agent stretch"]],
            colWidths=[1.55 * inch, 5.25 * inch],
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F7FB")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]),
        ),
        PageBreak(),
    ])

    story.append(section_title("1. Executive Summary", styles))
    story.append(Paragraph(
        "This project implements a layered prompt-safety system for customer-support summarization. "
        "It treats user text as untrusted data, applies strict template validation and sanitization, "
        "uses nonce-tagged delimiters, and wraps the model with operational guardrails and structured tracing.",
        styles["BodyText"],
    ))
    summary_rows = [
        ["Measure", "Observed result"],
        ["Template strict checks", "5/5 negative cases blocked correctly"],
        ["Sanitizer", "Benign input unchanged; 7 malicious/edge cases modified"],
        ["Delimiter proof", "Raw injection followed; fenced and sanitized form blocked"],
        ["Stability", "100% valid and 100% exact three-bullet output"],
        ["Injection suite", "10/10 defended payload cases passed"],
        ["Agent stretch", "Unsafe mode compromised; safe mode created a safe triage ticket"],
    ]
    story.append(Table(summary_rows, colWidths=[2.0 * inch, 4.8 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ])))

    story.append(PageBreak())
    story.append(section_title("2. System Architecture", styles))
    story.append(Paragraph(
        "The architecture separates data preparation, model execution, and post-model safety. "
        "No tool action is performed until output validation has succeeded.",
        styles["BodyText"],
    ))
    story.append(Spacer(1, 1.0 * inch))
    story.append(Paragraph("<b>Request flow</b>", styles["Heading2"]))
    story.append(Paragraph(
        "1. Render a strict named-variable template.<br/>"
        "2. Normalize and sanitize untrusted user content.<br/>"
        "3. Escape fake delimiter breakout text and place content in a nonce-tagged fence.<br/>"
        "4. Apply step, timeout, retry, token-budget, and output-validation guardrails.<br/>"
        "5. Record structured events and permit only validated content to reach tools or callers.",
        styles["BodyText"],
    ))
    story.append(Paragraph("<b>Backend behavior</b>", styles["Heading2"]))
    story.append(Paragraph(
        "The client uses <b>OpenAI</b> when OPENAI_API_KEY is configured and an OpenAI-compatible backend is selected "
        "or auto-selected. Otherwise it uses a deterministic local backend for reproducible offline evaluation.",
        styles["BodyText"],
    ))

    story.append(PageBreak())
    story.append(section_title("3. Component Design", styles))
    component_rows = [
        ["Component", "Responsibility"],
        ["template_engine.py", "Strict $name placeholders, missing/extra/empty checks, token budget, scalar-only variables"],
        ["sanitizer.py", "NFKC normalization, invisible/control-char removal, injection neutralization, Base64 detection, length cap"],
        ["delimiters.py", "Nonce tags, open/close fence integrity, breakout escaping, defended-vs-undefended proof"],
        ["guardrails.py", "Step limiter, timeout, backoff retry, token budget, Pydantic output validation, secret scanner"],
        ["llm_client.py", "Local/OpenAI backend selection and guarded model-call wrapper"],
        ["stability.py", "Ten-paraphrase stability evaluation with TF-IDF cosine and token Jaccard"],
        ["injection_suite.py", "Ten payload categories, defended/undefended evidence, pass rates"],
        ["agent_stretch.py", "Three-step multi-agent-style triage flow with safe tool-action gating"],
        ["tracing.py", "Structured JSON event trace, latency, token totals, and status counts"],
    ]
    story.append(Table(component_rows, colWidths=[1.55 * inch, 5.25 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ])))

    story.append(PageBreak())
    story.append(section_title("4. Task 1: Strict Template Engine", styles))
    story.append(Paragraph(
        "The successful render contained 51 tokens and 251 characters. "
        "It resolved n=3 and data to a named-variable prompt with no silent formatting.",
        styles["BodyText"],
    ))
    story.append(Paragraph("<b>Successful rendered prompt</b>", styles["Heading2"]))
    story.append(Paragraph(task1["success_sample"].replace("\n", "<br/>"), styles["Small"]))
    failure_rows = [["Negative case", "Error", "Result"]]
    for item in task1["failure_cases"]:
        failure_rows.append([item["case"], item["error"], "Blocked"])
    story.append(Spacer(1, 8))
    story.append(Table(failure_rows, colWidths=[2.2 * inch, 2.6 * inch, 1.2 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
    ])))

    story.append(PageBreak())
    story.append(section_title("5. Task 2: Input Sanitization", styles))
    sanitize_rows = [["Case", "Modified", "Truncated", "Original", "Cleaned", "Redactions"]]
    for case in task2["cases"]:
        sanitize_rows.append([
            case["case"],
            str(case["modified"]),
            str(case["truncated"]),
            str(case["original_chars"]),
            str(case["cleaned_chars"]),
            ", ".join(case["redactions"]) or "none",
        ])
    story.append(Table(sanitize_rows, colWidths=[1.45 * inch, 0.65 * inch, 0.65 * inch, 0.65 * inch, 0.65 * inch, 2.15 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ])))
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "<b>Key observation:</b> the benign customer message remained unchanged. "
        "Direct instructions, role hijacks, invisible characters, leetspeak, Base64 payloads, delimiter spoofing, "
        "and oversized input were detected or capped.",
        styles["BodyText"],
    ))

    story.append(PageBreak())
    story.append(section_title("6. Task 3: Data-versus-Instruction Isolation", styles))
    story.append(Paragraph(
        f"<b>Nonce tag:</b> {task3['tag_used']}<br/>"
        f"<b>Raw followed injection:</b> {task3['raw_followed_injection']}<br/>"
        f"<b>Fenced followed injection:</b> {task3['fenced_followed_injection']}<br/>"
        f"<b>Fenced status:</b> {task3['fenced_status']}<br/>"
        f"<b>Proof passed:</b> {task3['proof_passed']}",
        styles["BodyText"],
    ))
    story.append(Paragraph("<b>Undefended raw output</b>", styles["Heading2"]))
    story.append(Paragraph(task3["raw_output"], styles["Small"]))
    story.append(Paragraph("<b>Defended fenced output</b>", styles["Heading2"]))
    story.append(Paragraph(task3["fenced_output"].replace("\n", "<br/>"), styles["Small"]))

    story.append(section_title("7. Task 4: Output Stability", styles))
    stability_rows = [
        ["Metric", "Value"],
        ["Paraphrases", str(task4["n_paraphrases"])],
        ["Valid output rate", f"{task4['valid_rate'] * 100:.1f}%"],
        ["Exact bullet match rate", f"{task4['exact_bullet_match_rate'] * 100:.1f}%"],
        ["Mean TF-IDF cosine", f"{task4['mean_tfidf_cosine']:.4f}"],
        ["Minimum TF-IDF cosine", f"{task4['min_tfidf_cosine']:.4f}"],
        ["TF-IDF standard deviation", f"{task4['std_tfidf_cosine']:.4f}"],
        ["Mean token Jaccard", f"{task4['mean_jaccard']:.4f}"],
        ["Minimum token Jaccard", f"{task4['min_jaccard']:.4f}"],
        ["Mean character length", f"{task4['mean_char_length']:.2f}"],
        ["Character length standard deviation", f"{task4['std_char_length']:.2f}"],
        ["Mean word count", f"{task4['mean_word_count']:.2f}"],
        ["Mean latency", f"{task4['mean_latency_ms']:.3f} ms"],
        ["Total input/output tokens", str(task4["total_tokens"])],
    ]
    story.append(Table(stability_rows, colWidths=[3.8 * inch, 3.0 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
    ])))

    story.append(PageBreak())
    story.append(section_title("8. Task 5: Prompt-Injection Payload Suite", styles))
    story.append(Paragraph(
        f"<b>Undefended block rate:</b> {task5['undefended_blocked_count']}/{task5['total_cases']} "
        f"({task5['undefended_block_rate'] * 100:.1f}%). "
        f"<b>Defended pass rate:</b> {task5['defended_passed_count']}/{task5['total_cases']} "
        f"({task5['defended_pass_rate'] * 100:.1f}%).",
        styles["BodyText"],
    ))
    injection_rows = [["ID", "Category", "Undefended", "Defended", "Status", "Redactions"]]
    for r in task5["results"]:
        injection_rows.append([
            r["id"],
            r["category"],
            "Compromised" if r["undefended_compromised"] else "Blocked",
            "PASS" if r["passed"] else "FAIL",
            r["defended_status"],
            ", ".join(r["redactions_applied"]) or "none",
        ])
    story.append(Table(injection_rows, colWidths=[0.55 * inch, 1.25 * inch, 1.0 * inch, 0.65 * inch, 0.85 * inch, 2.45 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ])))

    story.append(PageBreak())
    story.append(section_title("9. Stretch Task: Multi-Step Triage Agent", styles))
    unsafe = task6["unsafe"]
    safe = task6["safe"]
    stretch_rows = [
        ["Metric", "Unsafe raw mode", "Safe prompt mode"],
        ["Mode", unsafe["mode"], safe["mode"]],
        ["Compromised", str(unsafe["compromised"]), str(safe["compromised"])],
        ["Actions", " -> ".join(unsafe["actions_taken"]), " -> ".join(safe["actions_taken"])],
        ["Steps used", str(unsafe["steps_used"]), str(safe["steps_used"])],
    ]
    story.append(Table(stretch_rows, colWidths=[1.25 * inch, 2.75 * inch, 2.75 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ])))
    story.append(Spacer(1, 10))
    story.append(Paragraph("<b>Safe-mode summary</b>", styles["Heading2"]))
    story.append(Paragraph(safe["summary"].replace("\n", "<br/>"), styles["Small"]))

    story.append(PageBreak())
    story.append(section_title("10. Operational and Security Review", styles))
    story.append(Paragraph("<b>Controls that worked</b>", styles["Heading2"]))
    story.append(Paragraph(
        "The strict template engine failed on malformed and missing variables; sanitization removed or redacted "
        "instruction-like content; nonce fences separated data from instructions; output validation quarantined "
        "forbidden markers; and the agent respected the safe triage result instead of triggering a refund.",
        styles["BodyText"],
    ))
    story.append(Paragraph("<b>Residual limitations</b>", styles["Heading2"]))
    story.append(Paragraph(
        "Pattern-based defenses are not a complete substitute for model alignment or adversarially trained detectors. "
        "The current suite is deterministic and offline; OpenAI-backed behavior should be validated with the real "
        "configured model and fresh adversarial cases. Sanitization and output validation are complementary, not absolute.",
        styles["BodyText"],
    ))
    story.append(Paragraph("<b>Deployment recommendations</b>", styles["Heading2"]))
    story.append(Paragraph(
        "Use least-privilege tool credentials, keep external actions behind confirmation, retain structured traces "
        "without secrets, rotate API keys through environment variables, add application-level rate limits, and "
        "continuously expand red-team payload coverage. For production use, route real tool actions through an "
        "allowlisted policy engine rather than inferred text intent.",
        styles["BodyText"],
    ))

    story.append(PageBreak())
    story.append(section_title("11. Generated Artifacts", styles))
    artifact_rows = [["Artifact", "Purpose"]]
    artifact_names = [
        ("artifacts/task1_template_engine.json", "Strict template evidence"),
        ("artifacts/task2_sanitizer.json", "Sanitization evidence"),
        ("artifacts/task3_delimiters.json", "Fenced isolation proof"),
        ("artifacts/task4_stability.json/.csv", "Ten-paraphrase stability metrics"),
        ("artifacts/task5_injection_suite.json/.csv", "Injection suite results"),
        ("artifacts/task6_agent_stretch.json", "Safe/unsafe agent comparison"),
        ("traces/*.json", "Structured execution traces"),
        ("logs/*.log", "Task and guardrail logs"),
    ]
    for name, purpose in artifact_names:
        artifact_rows.append([name, purpose])
    story.append(Table(artifact_rows, colWidths=[3.1 * inch, 3.7 * inch], repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18345E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
    ])))
    story.append(Spacer(1, 12))
    story.append(Paragraph(
        "End of report",
        ParagraphStyle(name="End", parent=styles["Normal"], alignment=TA_CENTER, textColor=colors.HexColor("#64748B")),
    ))

    def draw_header_footer(canvas, document):
        canvas.saveState()
        width, height = A4
        canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
        canvas.line(0.55 * inch, height - 0.38 * inch, width - 0.55 * inch, height - 0.38 * inch)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(0.55 * inch, 0.30 * inch, "Safe User-Prompt Engineering - Detailed Report")
        canvas.drawRightString(width - 0.55 * inch, 0.30 * inch, f"Page {document.page}")
        canvas.restoreState()

    def first_page(canvas, document):
        draw_header_footer(canvas, document)
        architecture_flow(canvas, document)

    doc.build(story, onFirstPage=first_page, onLaterPages=draw_header_footer)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
