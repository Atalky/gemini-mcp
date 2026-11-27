# gemini-mcp

A minimal MCP server that lets Claude hand heavy reading to cheaper models and get back only a short summary.

- **Gemini** reads large local files (logs, docs, code) on its free tier.
- **Perplexity** finds web pages, and Gemini summarizes them, for live research with sources.

Claude never loads the full file or the web pages into its context. It only sees the summary, which saves tokens on every task that would otherwise mean reading something big.

## How it works

An MCP server is a small program that gives an AI assistant extra tools. Claude Code starts `server.py` in the background and talks to it over stdin/stdout: it writes a tool call in, and the server writes the result back. No web server or ports are involved.

```
Claude Code ──tool call──▶ server.py ──file + question──▶ Gemini
     ▲                         │
     └──────short summary──────┘
```

Web research adds a search step before Gemini:

```
query ─▶ Perplexity Search ─▶ Gemini finds gaps ─▶ follow-up searches ─▶ new results only ─▶ Gemini summary ─▶ quote check ─▶ Claude
```

## Tools

| Tool | Input | What it does | Cost |
|---|---|---|---|
| `gemini_summarize` | `file_path`, `question` | Reads a local file and returns a dense bulleted summary answering the question | Free tier (`gemini-3.5-flash`) |
| `perplexity_research` | `query` | Searches the web in up to two rounds, then returns a bulleted summary with checked quotes and source URLs | About $0.01 per call (2 searches). Works with sign-up credits |

The tools are independent. Claude picks one based on the question: Gemini for "what does this file say", Perplexity for "what is true on the web right now".

### Why these settings

- **`gemini-3.5-flash`**: on the free tier and handles very large inputs. The newer 3.7 and 3.8 Flash models were often overloaded (503 errors) during testing.
- **Minimal thinking**: in a side-by-side test on the same question, minimal took 17 s, low took 70 s and the default took 100 s, with the same share of verified bullets. It cut web research from 362 s to 47 s. Rerun the comparison with `thinking_experiment.py`.
- **10 search results per round**: Perplexity's own default. Enough sources to cross-check claims without paying to read pages that rarely add anything.
- **Two search rounds**: after the first search, Gemini lists up to 3 follow-up queries for what's still missing. Results already seen are dropped, so each round only adds new sources, and the loop stops early when nothing new turns up. The follow-ups share one request, so a full call is 2 searches.
- **"Dense bulleted summary" instructions**: short answers keep Claude's context small, which is the point of the whole project.

## Verification without a second model

Each model has to show its evidence, and plain code checks it. No extra API calls are made.

- **Gemini** ends every bullet with a word-for-word quote from the file, like `<quote>exact text</quote>`. `server.py` searches the file for each quote. A bullet whose quote isn't found gets marked `[UNVERIFIED]`, and the result ends with a line like `Verified 7/8 bullets against the file.`
- **Web research** works the same way, only stricter. Each bullet cites a result number like `[3]`, and its quote has to appear in that specific result's snippet. The source URLs are added by code from Perplexity's results, so the model can't make up a link.

String matching is free and can't be talked into agreeing with a wrong answer. Asking a second model to check the first would double the cost and still rely on an AI's judgment. The check proves the quoted evidence exists. It doesn't prove the claim drawn from it is right.

## Cost and quality tracking

Every call is appended to `usage_log.jsonl`: time, model, wait, tokens read, thinking tokens, answer tokens, bullets verified, cost and any error. Failed calls are logged too, since availability is part of what a model costs.

### Results dashboard

`results_dashboard.html` is a single page you open in any browser. It shows totals, where each Gemini call's tokens went, every architecture decision, and the full call log. It needs no server or internet connection.

The page is a snapshot. After new test runs, rebuild it:

```powershell
.venv\Scripts\python.exe export_report.py
```

This reads `usage_log.jsonl` and `report/decisions.json` and fills `report/results_dashboard_template.html` with the data. To change how the dashboard looks, edit the template, not the generated file.

`report/decisions.json` is the decision log: every choice made for cost and trust, what it was chosen over, its cost and trust effects, and the evidence. Add an entry whenever the architecture changes.

### First results (Nov 27, 2026)

| Metric | Value |
|---|---|
| Calls that succeeded | 2 of 3. The failure was Perplexity's paid-credits error |
| Money spent | $0.00 |
| Average wait | 69 s |
| Bullets verified | 9 of 10 (90%). The one miss was a false alarm from Markdown bold markers, now fixed |
| Claude context saved | About 86%: roughly 412 tokens sent to Claude out of 2,854 Gemini read |
| Gemini thinking tokens | 2,927, for 381 tokens of answer |

These came from small test files, so the context saving is understated. A large log file would save far more.

### After switching to the Search API and minimal thinking

| Test | Wait | Verified | Results | Cost |
|---|---|---|---|---|
| Ableton sidechain effects (default thinking) | 362 s | 4/4 | 20 unique | $0.01 |
| Ableton sidechain effects (minimal thinking) | 47 s | 5/5 | 17 unique, 3 repeats skipped | $0.01 |
| Junior ML jobs in AI safety | 40 s | 10/10 | 20 unique | $0.01 |

The job search found 10 openings with application links. On its own, Gemini wrote follow-up searches targeting job boards such as Greenhouse and Lever. It also showed the limit of quote checking: one bullet called a role "junior" while its quote didn't say so. The check proves each quote is real, not that every word around it is. Job listings also go out of date, so confirm on the company's site before applying.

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
- `PERPLEXITY_API_KEY`: from the [Perplexity console](https://console.perplexity.ai). The Search API used here works with sign-up credits.

`.env` is gitignored, so keys never get committed.

## Use it with Claude Code

Register the server once, and every new Claude Code session can call both tools:

```powershell
claude mcp add --scope user gemini-mcp -- C:\path\to\gemini-mcp\.venv\Scripts\python.exe C:\path\to\gemini-mcp\server.py
claude mcp list
```

`claude mcp list` should show `gemini-mcp ... ✔ Connected`. `--scope user` makes the tools available in every project. Tools load when a session starts, so open a new session after registering. Every call made from a real session is logged too.

## Testing

```powershell
.venv\Scripts\python.exe smoke_test.py
```

This makes real calls to each tool, prints the results or errors, and logs every call to `usage_log.jsonl`. Add `gemini` or `research` to run just one tool. Then run `export_report.py` to update the dashboard.

To compare Gemini's thinking levels on the same task:

```powershell
.venv\Scripts\python.exe thinking_experiment.py MINIMAL LOW default
```

## Perplexity: why the Search API

Perplexity has two ways to do this:

| | Agent API | Search API (used here) |
|---|---|---|
| Returns | A written answer with sources | A raw list of links and snippets |
| Who reads the pages | Perplexity's model | Gemini, on its free tier |
| Cost | Model tokens + search fees | $0.005 per request (up to 5 queries) |
| Sign-up credits | Not accepted. Needs paid credits | Accepted |
| Quote checking | Not possible for free: only a URL per claim | Every quote checked against the cited snippet |

The project started on the Agent API, but every call returned `403: The Agent API requires paid credits`. Switching to the Search API fixed that and also made web answers checkable. The tradeoffs are that Gemini sees snippets rather than whole pages, and the search loop is capped at two rounds.

## Known limits

- **Claude can't see what the summary left out.** Quote checking catches invented evidence, not missing points. Before quote checking was added, Gemini described the Perplexity call as using the "Search API" when the code uses the Agent API. Check important claims against the source before acting on them.
- **Snippets, not whole pages.** Web research summarizes the excerpts Perplexity returns, which suits facts better than deep reading.
- **Thinking results come from one run per level.** Latency also depends on how busy Google's servers are, so rerun `thinking_experiment.py` before relying on the exact numbers.

## Code map

`server.py`, top to bottom:

| Part | What it's for |
|---|---|
| Imports and setup | Load keys from `.env`, create the MCP server and the Gemini client |
| Settings (`GEMINI_MODEL`, `SEARCH_MAX_RESULTS`, ...) | Every tunable choice in one place |
| `log_call` | Appends one JSON line per call to `usage_log.jsonl` |
| `normalize`, `verify_bullets` | The quote check: plain string matching, no AI |
| `ask_gemini` | One Gemini call, returning the answer plus token counts |
| `gemini_summarize` | Tool 1: a local file becomes a verified summary |
| `search_web`, `follow_up_queries` | Calls Perplexity's Search API, and asks Gemini what's still missing |
| `perplexity_research` | Tool 2: the two-round search loop, summary and quote check |
| `mcp.run()` | Starts listening for Claude over stdin/stdout |

Helper scripts:

- `smoke_test.py`: real calls to each tool
- `thinking_experiment.py`: compares Gemini thinking levels on the same task
- `export_report.py`: rebuilds `results_dashboard.html` from the log

## Notes on the libraries

- `mcp` (v2): the official MCP Python SDK. Version 2 renamed `FastMCP` to `MCPServer`. Older tutorials still use the old name.
- `google-genai`: Google's official Gemini SDK.
- `httpx`: sends the HTTP request to Perplexity's Search API.
- `python-dotenv`: loads keys from `.env`.

Built with help from Claude Code.
