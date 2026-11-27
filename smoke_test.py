from pathlib import Path

import server

# Makes one real call to each tool. Perplexity calls cost a fraction of a cent.

print("=== gemini_summarize ===")
try:
    print(server.gemini_summarize(
        str(Path(__file__).parent / "server.py"),
        "What tools does this MCP server expose and what does each do?",
    ))
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {e}")

print("\n=== perplexity_research ===")
try:
    print(server.perplexity_research("What is the latest stable Python version?"))
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {e}")
