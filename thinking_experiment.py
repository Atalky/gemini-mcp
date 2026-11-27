import sys
from pathlib import Path

import server

# Runs the same summary at different Gemini thinking levels so speed, tokens
# and verified bullets can be compared in the dashboard. Gemini is free.

HERE = Path(__file__).parent
levels = sys.argv[1:] or ["MINIMAL", "LOW"]

for level in levels:
    server.GEMINI_THINKING_LEVEL = None if level == "default" else level
    print(f"=== thinking_level={level} ===")
    try:
        result = server.gemini_summarize(
            str(HERE / "README.md"), "What are the known limits and costs of this project?"
        )
        print(result.splitlines()[-1])
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")
