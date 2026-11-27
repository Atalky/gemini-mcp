import json
from datetime import datetime, timezone
from pathlib import Path

# Rebuilds results_dashboard.html from usage_log.jsonl and report/decisions.json.

HERE = Path(__file__).parent
LOG_PATH = HERE / "usage_log.jsonl"
DECISIONS_PATH = HERE / "report" / "decisions.json"
TEMPLATE_PATH = HERE / "report" / "results_dashboard_template.html"
DASHBOARD_PATH = HERE / "results_dashboard.html"

FIELDS = [
    "timestamp", "tool", "model", "ok", "latency_s",
    "input_tokens", "output_tokens", "thinking_tokens",
    "returned_chars", "bullets", "verified_bullets", "sourced_bullets",
    "cost_usd", "error", "thinking_level",
    "rounds", "search_requests", "unique_results", "duplicates_skipped",
]

rows = []
for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    record = json.loads(line)
    rows.append({field: record.get(field) for field in FIELDS})

report_data = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "calls": rows,
    "decisions": json.loads(DECISIONS_PATH.read_text(encoding="utf-8")),
}
# "</" is escaped so text in the data can't close the <script> tag it sits in.
embedded = json.dumps(report_data).replace("</", "<\\/")
html = TEMPLATE_PATH.read_text(encoding="utf-8").replace("__REPORT_DATA__", embedded)
DASHBOARD_PATH.write_text(html, encoding="utf-8")

print(f"Rebuilt {DASHBOARD_PATH.name} from {len(rows)} logged calls")
