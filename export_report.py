import json
from pathlib import Path

# Turns usage_log.jsonl into report/calls.json for the cost dashboard.

HERE = Path(__file__).parent
LOG_PATH = HERE / "usage_log.jsonl"
OUT_PATH = HERE / "report" / "calls.json"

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

OUT_PATH.parent.mkdir(exist_ok=True)
OUT_PATH.write_text(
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
print(f"Wrote {len(rows)} calls to {OUT_PATH}")
