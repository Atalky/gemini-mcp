import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from mcp.server.mcpserver import MCPServer
from perplexity import Perplexity

# Reads GEMINI_API_KEY and PERPLEXITY_API_KEY from the local .env file.
load_dotenv()

mcp = MCPServer("gemini-mcp")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
# Picks up PERPLEXITY_API_KEY from the environment automatically.
perplexity_client = Perplexity()

GEMINI_MODEL = "gemini-3.5-flash"
PERPLEXITY_EFFORT = "low"

# Matches Perplexity's own Search API default: enough sources to cross-check
# claims without paying to read pages that rarely add anything new.
SEARCH_MAX_RESULTS = 10

# Every call is appended here so cost, speed and accuracy can be compared later.
LOG_PATH = Path(__file__).parent / "usage_log.jsonl"

QUOTE_PATTERN = re.compile(r"<quote>(.+?)</quote>", re.DOTALL)
URL_PATTERN = re.compile(r"https?://\S+")


def log_call(record: dict) -> None:
    record["timestamp"] = datetime.now(timezone.utc).isoformat()
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


# Ignores whitespace and Markdown bold/italic markers, which models drop when quoting.
def normalize(text: str) -> str:
    return " ".join(text.replace("*", "").replace("_", "").split())


def is_bullet(line: str) -> bool:
    return line.lstrip().startswith(("-", "*"))


# Checks each bullet's quotes against the source with plain string matching.
# No second model is involved, so this costs nothing and can't be talked into
# agreeing with a wrong answer.
def verify_quotes(summary: str, source: str) -> tuple[str, int, int]:
    source_text = normalize(source)
    checked_lines = []
    bullets = verified = 0

    for line in summary.splitlines():
        if is_bullet(line):
            bullets += 1
            quotes = QUOTE_PATTERN.findall(line)
            if quotes and all(normalize(q) in source_text for q in quotes):
                verified += 1
            else:
                line += " [UNVERIFIED]"
        checked_lines.append(line)

    return "\n".join(checked_lines), bullets, verified


# Sends a large local file to Gemini so only the summary reaches Claude's context.
@mcp.tool()
def gemini_summarize(file_path: str, question: str) -> str:
    content = Path(file_path).read_text(encoding="utf-8")

    prompt = (
        f"{question}\n\n"
        "Return only a dense, factual bulleted summary. "
        "No preamble, no filler, no restating the question.\n"
        "End every bullet with the exact supporting text copied word for word "
        "from the file, wrapped like <quote>exact text</quote>. Keep each quote "
        "under 20 words and never paraphrase inside it.\n\n"
        f"{content}"
    )

    start = time.perf_counter()
    try:
        # Flash is on Gemini's free tier and handles very large inputs.
        response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    except Exception as e:
        log_call({
            "tool": "gemini_summarize",
            "model": GEMINI_MODEL,
            "ok": False,
            "error": f"{type(e).__name__}: {str(e)[:120]}",
            "latency_s": round(time.perf_counter() - start, 2),
        })
        raise
    latency = round(time.perf_counter() - start, 2)

    summary, bullets, verified = verify_quotes(response.text, content)
    usage = response.usage_metadata

    log_call({
        "tool": "gemini_summarize",
        "model": GEMINI_MODEL,
        "ok": True,
        "latency_s": latency,
        "source_chars": len(content),
        "input_tokens": usage.prompt_token_count or 0,
        "output_tokens": usage.candidates_token_count or 0,
        "thinking_tokens": usage.thoughts_token_count or 0,
        "returned_chars": len(summary),
        "bullets": bullets,
        "verified_bullets": verified,
        "cost_usd": 0.0,
    })

    return f"{summary}\n\nVerified {verified}/{bullets} bullets against the file."


# Live web research through Perplexity. Paid per call, so use only when
# current or sourced information is actually needed.
@mcp.tool()
def perplexity_research(query: str) -> str:
    start = time.perf_counter()
    try:
        response = perplexity_client.responses.create(
            # Cheapest effort level that still does multi-step research.
            effort=PERPLEXITY_EFFORT,
            input=query,
            # Short answers keep the result small in Claude's context.
            instructions=(
                "Return only a dense, factual bulleted summary. "
                "End every bullet with the source URL it came from. "
                "No preamble, no filler, no restating the question."
            ),
            tools=[{"type": "web_search", "max_results": SEARCH_MAX_RESULTS}],
        )
    except Exception as e:
        log_call({
            "tool": "perplexity_research",
            "model": f"effort={PERPLEXITY_EFFORT}",
            "ok": False,
            "error": f"{type(e).__name__}: {str(e)[:120]}",
            "latency_s": round(time.perf_counter() - start, 2),
        })
        raise
    latency = round(time.perf_counter() - start, 2)

    answer = response.output_text
    lines = [line for line in answer.splitlines() if is_bullet(line)]
    sourced = sum(1 for line in lines if URL_PATTERN.search(line))

    log_call({
        "tool": "perplexity_research",
        "model": f"effort={PERPLEXITY_EFFORT}",
        "ok": True,
        "latency_s": latency,
        "returned_chars": len(answer),
        "bullets": len(lines),
        "sourced_bullets": sourced,
        "usage": response.usage.model_dump() if response.usage else None,
    })

    return f"{answer}\n\n{sourced}/{len(lines)} bullets cite a source URL."


if __name__ == "__main__":
    # Runs over stdin/stdout, which is how Claude Code talks to the server.
    mcp.run()
