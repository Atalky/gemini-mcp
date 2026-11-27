import sys
from pathlib import Path

import server

# Makes real calls to each tool. Every call is logged to usage_log.jsonl.
# A research call costs about $0.01 in Perplexity searches; Gemini is free.
# Pass "gemini" or "research" to run only one tool.

HERE = Path(__file__).parent
only = sys.argv[1] if len(sys.argv) > 1 else None

if only in (None, "gemini"):
    for path, question in [
        (HERE / "server.py", "What tools does this MCP server expose and what does each do?"),
        (HERE / "README.md", "What are the known limits and costs of this project?"),
    ]:
        print(f"=== gemini_summarize: {path.name} ===")
        try:
            print(server.gemini_summarize(str(path), question))
        except Exception as e:
            print(f"FAILED: {type(e).__name__}: {e}")
        print()

if only in (None, "research"):
    print("=== perplexity_research ===")
    try:
        print(server.perplexity_research(
            "Which Ableton Live 12 audio effects are commonly used for sidechain compression in techno?"
        ))
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")
