import json
from datetime import datetime, timezone
from pathlib import Path

# Turns usage_log.jsonl into report/calls.json and rebuilds results_dashboard.html.

HERE = Path(__file__).parent
LOG_PATH = HERE / "usage_log.jsonl"
CALLS_PATH = HERE / "report" / "calls.json"
DECISIONS_PATH = HERE / "report" / "decisions.json"
TEMPLATE_PATH = HERE / "report" / "results_dashboard_template.html"
DASHBOARD_PATH = HERE / "results_dashboard.html"

FIELDS = [
    "timestamp", "tool", "model", "ok", "latency_s",
    "input_tokens", "output_tokens", "thinking_tokens",
    "returned_chars", "bullets", "verified_bullets", "sourced_bullets",
    "cost_usd", "error",
]

rows = []
for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    record = json.loads(line)
    rows.append({field: record.get(field) for field in FIELDS})

CALLS_PATH.parent.mkdir(exist_ok=True)
CALLS_PATH.write_text(
    json.dumps(
        {
            "rows": rows,
            "meta": [
                {"label": "export_report.py", "value": Path(__file__).read_text(encoding="utf-8"),
                 "type": "code", "lang": "python"},
                {"label": "Input", "value": "usage_log.jsonl"},
            ],
        },
        indent=2,
    ),
    encoding="utf-8",
)

report_data = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "calls": rows,
    "decisions": json.loads(DECISIONS_PATH.read_text(encoding="utf-8")),
}
# "</" is escaped so text in the data can't close the <script> tag it sits in.
embedded = json.dumps(report_data).replace("</", "<\\/")
html = TEMPLATE_PATH.read_text(encoding="utf-8").replace("__REPORT_DATA__", embedded)
DASHBOARD_PATH.write_text(html, encoding="utf-8")

print(f"Wrote {len(rows)} calls to {CALLS_PATH.name} and rebuilt {DASHBOARD_PATH.name}")
