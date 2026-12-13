# session-cost

[![tests](https://github.com/quietcontext/session-cost/actions/workflows/test.yml/badge.svg)](https://github.com/quietcontext/session-cost/actions/workflows/test.yml)
[![site](https://img.shields.io/badge/site-live-22C55E)](https://quietcontext.github.io/session-cost/)

See how many tokens your Claude Code sessions have billed, and why long ones get expensive.

Claude Code re-sends the whole conversation on every request. A token that enters the context at request N is billed again on every request after it, so a session's input cost grows with the **square** of its length. Prompt caching makes those repeats cheaper, but they are still billed.

`session-cost` reads the transcripts Claude Code already keeps on your machine and tells you where the tokens went.

**[Interactive explainer and calculator →](https://quietcontext.github.io/session-cost/)**

## Install

One file, Python 3.10+, standard library only.

```bash
curl -O https://raw.githubusercontent.com/quietcontext/session-cost/main/session_cost.py
python session_cost.py
```

## Usage

```bash
python session_cost.py                   # latest session of the current project
python session_cost.py --top 10          # your most expensive sessions
python session_cost.py --all             # totals across every project
python session_cost.py --file s.jsonl    # one specific transcript
python session_cost.py --json            # machine-readable output
```

Example:

```
=== session 3f9a21c0 ===
requests        : 312
context now     : 418,206 tok   (peak 418,206)
input billed    : 71,904,553 tok
  of which cache: 70,118,240 tok (97.5%)
output          : 402,117 tok
avg per request : 230,463 tok

At this depth, every 10k tokens added to the context now will cost
~1,560,000 billed tokens by the end of the session (assuming 156 more requests).
VERDICT: expensive session. If the next topic doesn't need this history,
start a new session: the same work costs a fraction.
```

## How it works

- Finds transcripts in `~/.claude/projects` (or `$CLAUDE_CONFIG_DIR/projects`).
- For each assistant message, adds `input_tokens + cache_creation_input_tokens + cache_read_input_tokens`: the full context sent with that request. Requests logged on several lines are counted once.
- The verdict estimates the marginal cost of new context: tokens added now are re-sent with every remaining request.

Counts are tokens, not dollars: prices differ by model and change over time. Multiply by your model's rates if you need a figure.

## Privacy

Everything runs locally. The script only reads files; it makes no network calls.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Licence

MIT. Not affiliated with Anthropic.
