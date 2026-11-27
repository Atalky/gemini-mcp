# gemini-mcp

A minimal MCP server that lets Claude hand heavy reading to cheaper models and get back only a short summary.

- **Gemini** reads large local files (logs, docs, code) on its free tier.
- **Perplexity** does live web research with sources.

Claude never loads the full file or the web pages into its context. It only sees the summary, which saves tokens on every task that would otherwise mean reading something big.

## How it works

An MCP server is a small program that gives an AI assistant extra tools. Claude Code starts `server.py` in the background and talks to it over stdin/stdout: it writes a tool call in, and the server writes the result back. No web server or ports are involved.

```
Claude Code ──tool call──▶ server.py ──file + question──▶ Gemini
     ▲                         │
     └──────short summary──────┘
```

## Tools

| Tool | Input | What it does | Cost |
|---|---|---|---|
| `gemini_summarize` | `file_path`, `question` | Reads a local file and returns a dense bulleted summary answering the question | Free tier (`gemini-3.5-flash`) |
| `perplexity_research` | `query` | Searches the web (up to 10 results) and returns a bulleted summary with source URLs | Under a cent per call. Needs paid credits |

The tools are independent. Claude picks one based on the question: Gemini for "what does this file say", Perplexity for "what is true on the web right now".

### Why these settings

- **`gemini-3.5-flash`**: on the free tier and handles very large inputs. The newer 3.7 and 3.8 Flash models were often overloaded (503 errors) during testing.
- **Perplexity `effort="low"`**: the cheapest level that still does multi-step research.
- **10 search results**: Perplexity's own default. Enough sources to cross-check claims without paying to read pages that rarely add anything.
- **"Dense bulleted summary" instructions**: short answers keep Claude's context small, which is the point of the whole project.

## Setup

Requires Python 3.10+.

```powershell
git clone https://github.com/Atalky/gemini-mcp.git
cd gemini-mcp
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Fill in `.env` with your keys:

- `GEMINI_API_KEY`: free from [Google AI Studio](https://aistudio.google.com/apikey)
- `PERPLEXITY_API_KEY`: from the [Perplexity console](https://console.perplexity.ai). The Agent API only works with paid credits. Sign-up credits don't count.

`.env` is gitignored, so keys never get committed.

## Testing

```powershell
.venv\Scripts\python.exe smoke_test.py
```

This makes one real call to each tool and prints the result or the error.

## Perplexity: Agent API vs Search API

This project uses the **Agent API** with its `web_search` tool. It's a different product from Perplexity's **Search API**.

| | Agent API + `web_search` (used here) | Search API |
|---|---|---|
| Returns | A written answer with sources | A raw list of links and snippets |
| Who reads the pages | Perplexity's model | Nobody. You have to process the results |
| Cost | Model tokens + $2.50 per 1,000 searches | Search fee only |

The Agent API fits this pipeline because it returns a finished summary.

## Known limits

- **Claude can't see what the summary left out.** A summary can be confident and still wrong. During testing, Gemini described the Perplexity call as using the "Search API" when the code uses the Agent API. Check important claims against the source before acting on them.
- **Perplexity needs paid credits** before `perplexity_research` will work.

## Notes on the libraries

- `mcp` (v2): the official MCP Python SDK. Version 2 renamed `FastMCP` to `MCPServer`. Older tutorials still use the old name.
- `google-genai`: Google's official Gemini SDK.
- `perplexityai`: Perplexity's official SDK. `client.responses.create(...)` calls the Agent API.
- `python-dotenv`: loads keys from `.env`.

Built with help from Claude Code.
