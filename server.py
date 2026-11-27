import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp.server.mcpserver import MCPServer

# Reads GEMINI_API_KEY and PERPLEXITY_API_KEY from the local .env file.
load_dotenv()

mcp = MCPServer("gemini-mcp")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

GEMINI_MODEL = "gemini-3.5-flash"
# How much hidden reasoning Gemini does before answering. In testing, MINIMAL
# was about 6x faster than the default with the same share of verified bullets,
# and the quote check still flags anything unsupported. None uses the default.
GEMINI_THINKING_LEVEL = "MINIMAL"

# Perplexity's Search API returns ranked links and snippets with no AI answer.
# Unlike the Agent API, it accepts sign-up credits.
SEARCH_URL = "https://api.perplexity.ai/search"
# Matches Perplexity's own default: enough sources to cross-check claims
# without paying to read pages that rarely add anything new.
SEARCH_MAX_RESULTS = 10
# One initial search plus one round of follow-ups for gaps.
SEARCH_MAX_ROUNDS = 2
# Perplexity bills $5 per 1,000 requests, and up to 5 queries in one request
# count as a single request.
SEARCH_COST_PER_REQUEST = 0.005

# Every call is appended here so cost, speed and accuracy can be compared later.
LOG_PATH = Path(__file__).parent / "usage_log.jsonl"

QUOTE_PATTERN = re.compile(r"<quote>(.+?)</quote>", re.DOTALL)
CITE_PATTERN = re.compile(r"\[(\d+)\]")


def log_call(record: dict) -> None:
    record["timestamp"] = datetime.now(timezone.utc).isoformat()
    record["thinking_level"] = GEMINI_THINKING_LEVEL or "default"
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


# Ignores whitespace and Markdown bold/italic markers, which models drop when quoting.
def normalize(text: str) -> str:
    return " ".join(text.replace("*", "").replace("_", "").split())


def is_bullet(line: str) -> bool:
    return line.lstrip().startswith(("-", "*"))


# Checks each bullet's quotes with plain string matching against the text it
# claims to come from. No second model is involved, so this costs nothing and
# can't be talked into agreeing with a wrong answer.
def verify_bullets(summary: str, source_text_for) -> tuple[str, int, int]:
    checked_lines = []
    bullets = verified = 0

    for line in summary.splitlines():
        if is_bullet(line):
            bullets += 1
            quotes = QUOTE_PATTERN.findall(line)
            source = normalize(source_text_for(line))
            if quotes and all(normalize(q) in source for q in quotes):
                verified += 1
            else:
                line += " [UNVERIFIED]"
        checked_lines.append(line)

    return "\n".join(checked_lines), bullets, verified


def ask_gemini(prompt: str) -> tuple[str, dict]:
    config = None
    if GEMINI_THINKING_LEVEL:
        config = types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=GEMINI_THINKING_LEVEL)
        )
    start = time.perf_counter()
    response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt, config=config)
    usage = response.usage_metadata
    return response.text or "", {
        "latency_s": time.perf_counter() - start,
        "input_tokens": usage.prompt_token_count or 0,
        "output_tokens": usage.candidates_token_count or 0,
        "thinking_tokens": usage.thoughts_token_count or 0,
    }


def add_usage(total: dict, usage: dict) -> None:
    for key, value in usage.items():
        total[key] = total.get(key, 0) + value


QUOTE_RULE = (
    "End every bullet with the exact supporting text copied word for word, "
    "wrapped like <quote>exact text</quote>. Keep each quote under 20 words "
    "and never paraphrase inside it."
)


# Sends a large local file to Gemini so only the summary reaches Claude's context.
@mcp.tool()
def gemini_summarize(file_path: str, question: str) -> str:
    content = Path(file_path).read_text(encoding="utf-8")

    prompt = (
        f"{question}\n\n"
        "Return only a dense, factual bulleted summary. "
        "No preamble, no filler, no restating the question.\n"
        f"{QUOTE_RULE} Quotes must come from the file.\n\n"
        f"{content}"
    )

    try:
        text, usage = ask_gemini(prompt)
    except Exception as e:
        log_call({"tool": "gemini_summarize", "model": GEMINI_MODEL, "ok": False,
                  "error": f"{type(e).__name__}: {str(e)[:120]}"})
        raise

    summary, bullets, verified = verify_bullets(text, lambda line: content)

    log_call({
        "tool": "gemini_summarize",
        "model": GEMINI_MODEL,
        "ok": True,
        "latency_s": round(usage["latency_s"], 2),
        "source_chars": len(content),
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        "thinking_tokens": usage["thinking_tokens"],
        "returned_chars": len(summary),
        "bullets": bullets,
        "verified_bullets": verified,
        "cost_usd": 0.0,
    })

    return f"{summary}\n\nVerified {verified}/{bullets} bullets against the file."


def search_web(queries: list[str]) -> list[dict]:
    response = httpx.post(
        SEARCH_URL,
        headers={"Authorization": f"Bearer {os.environ['PERPLEXITY_API_KEY']}"},
        json={"query": queries if len(queries) > 1 else queries[0], "max_results": SEARCH_MAX_RESULTS},
        timeout=60,
    )
    response.raise_for_status()
    results = response.json().get("results", [])
    # A multi-query request may return one list of results per query.
    if results and isinstance(results[0], list):
        results = [r for group in results for r in group]
    return results


def format_sources(sources: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] {s.get('title', '')}\n{s.get('url', '')}\n{s.get('snippet', '')}"
        for i, s in enumerate(sources, start=1)
    )


# Asks Gemini what the results don't cover yet, as new search queries.
def follow_up_queries(question: str, sources: list[dict], usage: dict) -> list[str]:
    prompt = (
        f"Research question: {question}\n\n"
        f"Search results so far:\n\n{format_sources(sources)}\n\n"
        "List up to 3 new web search queries that would fill gaps these results "
        "leave in answering the question. One query per line, nothing else. "
        "If the results already cover the question, reply with exactly: NONE"
    )
    text, call_usage = ask_gemini(prompt)
    add_usage(usage, call_usage)
    if text.strip().upper().startswith("NONE"):
        return []
    lines = [line.strip(" -*0123456789.\"") for line in text.splitlines()]
    return [line for line in lines if line][:3]


# Live web research: Perplexity finds the pages, Gemini (free tier) summarizes
# them, and every quote is checked against the source it cites.
@mcp.tool()
def perplexity_research(query: str) -> str:
    start = time.perf_counter()
    usage: dict = {}
    seen: dict[str, dict] = {}
    queries = [query]
    all_queries: list[str] = []
    requests = duplicates = rounds = 0

    try:
        for round_number in range(SEARCH_MAX_ROUNDS):
            results = search_web(queries)
            requests += 1
            rounds += 1
            all_queries += queries

            new = [r for r in results if r.get("url") and r["url"] not in seen]
            duplicates += len(results) - len(new)
            for r in new:
                seen[r["url"]] = r

            # Stop when a round adds nothing new, or there are no rounds left.
            if not new or round_number == SEARCH_MAX_ROUNDS - 1:
                break
            queries = follow_up_queries(query, list(seen.values()), usage)
            if not queries:
                break

        sources = list(seen.values())
        prompt = (
            f"{query}\n\n"
            "Answer from these search results only. Return a dense, factual "
            "bulleted summary. No preamble, no filler.\n"
            "Cite the result number each bullet comes from, like [3]. "
            f"{QUOTE_RULE} Quotes must come from the cited result's text.\n\n"
            f"{format_sources(sources)}"
        )
        text, call_usage = ask_gemini(prompt)
        add_usage(usage, call_usage)
    except Exception as e:
        log_call({"tool": "perplexity_research", "model": f"search+{GEMINI_MODEL}", "ok": False,
                  "latency_s": round(time.perf_counter() - start, 2),
                  "search_requests": requests,
                  "cost_usd": round(requests * SEARCH_COST_PER_REQUEST, 4),
                  "error": f"{type(e).__name__}: {str(e)[:120]}"})
        raise

    def cited_text(line: str) -> str:
        numbers = [int(n) for n in CITE_PATTERN.findall(line) if 0 < int(n) <= len(sources)]
        return " ".join(f"{sources[n - 1].get('title', '')} {sources[n - 1].get('snippet', '')}" for n in numbers)

    summary, bullets, verified = verify_bullets(text, cited_text)

    # URLs come from Perplexity's results, never from the model, so none can be invented.
    cited = sorted({int(n) for n in CITE_PATTERN.findall(text) if 0 < int(n) <= len(sources)})
    source_list = "\n".join(f"[{n}] {sources[n - 1].get('url')}" for n in cited)

    log_call({
        "tool": "perplexity_research",
        "model": f"search+{GEMINI_MODEL}",
        "ok": True,
        "latency_s": round(time.perf_counter() - start, 2),
        "rounds": rounds,
        "search_requests": requests,
        "queries": all_queries,
        "unique_results": len(sources),
        "duplicates_skipped": duplicates,
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "thinking_tokens": usage.get("thinking_tokens", 0),
        "returned_chars": len(summary) + len(source_list),
        "bullets": bullets,
        "verified_bullets": verified,
        "cost_usd": round(requests * SEARCH_COST_PER_REQUEST, 4),
    })

    return (
        f"{summary}\n\nSources:\n{source_list}\n\n"
        f"Verified {verified}/{bullets} bullets against their cited sources. "
        f"{len(sources)} unique results from {requests} searches, {duplicates} repeats skipped."
    )


if __name__ == "__main__":
    # Runs over stdin/stdout, which is how Claude Code talks to the server.
    mcp.run()
