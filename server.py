import os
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

# Matches Perplexity's own Search API default: enough sources to cross-check
# claims without paying to read pages that rarely add anything new.
SEARCH_MAX_RESULTS = 10


# Sends a large local file to Gemini so only the summary reaches Claude's context.
@mcp.tool()
def gemini_summarize(file_path: str, question: str) -> str:
    content = Path(file_path).read_text()

    prompt = (
        f"{question}\n\n"
        "Return only a dense, factual bulleted summary. "
        "No preamble, no filler, no restating the question.\n\n"
        f"{content}"
    )

    # Flash is on Gemini's free tier and handles very large inputs.
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt,
    )

    return response.text


# Live web research through Perplexity. Paid per call, so use only when
# current or sourced information is actually needed.
@mcp.tool()
def perplexity_research(query: str) -> str:
    response = perplexity_client.responses.create(
        # Cheapest effort level that still does multi-step research.
        effort="low",
        input=query,
        # Short answers keep the result small in Claude's context.
        instructions=(
            "Return only a dense, factual bulleted summary with source URLs. "
            "No preamble, no filler, no restating the question."
        ),
        tools=[{"type": "web_search", "max_results": SEARCH_MAX_RESULTS}],
    )

    return response.output_text


if __name__ == "__main__":
    # Runs over stdin/stdout, which is how Claude Code talks to the server.
    mcp.run()
