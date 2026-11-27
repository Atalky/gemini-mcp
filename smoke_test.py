from pathlib import Path

import server

# Makes real calls to each tool. Every call is logged to usage_log.jsonl.
# Perplexity calls cost a fraction of a cent.

HERE = Path(__file__).parent

gemini_cases = [
    (HERE / "server.py", "What tools does this MCP server expose and what does each do?"),
    (HERE / "README.md", "What are the known limits and costs of this project?"),
]

for path, question in gemini_cases:
    print(f"=== gemini_summarize: {path.name} ===")
    try:
        print(server.gemini_summarize(str(path), question))
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")
    print()

print("=== perplexity_research ===")
try:
    print(server.perplexity_research("What is the latest stable Python version?"))
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {e}")
