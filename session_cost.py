#!/usr/bin/env python3
"""
session_cost.py - how many tokens a Claude Code session has cost, and why.

Claude Code re-sends the whole conversation on every request. Most of that
input is billed as cache reads, but it is still billed: a token that enters
the context at request N is paid for again on every request after it. So the
cost of a session grows with the SQUARE of its length, not linearly.

Usage:
  python session_cost.py                  # latest session of the current project
  python session_cost.py --all            # totals across every project
  python session_cost.py --top 10         # the 10 most expensive sessions
  python session_cost.py --file <.jsonl>  # one specific transcript
  python session_cost.py --json           # machine-readable output

Reads the transcripts Claude Code writes under ~/.claude/projects
(or $CLAUDE_CONFIG_DIR/projects). Standard library only, nothing is sent anywhere.
"""
import argparse
import glob
import json
import os
import re
import sys

__version__ = "1.0.1"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def projects_dir():
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "projects")


def fmt(n):
    return f"{int(n):,}"


def long_path(path):
    """On Windows, paths near 260 characters only open with the \\\\?\\ prefix."""
    if os.name != "nt" or path.startswith("\\\\"):
        return path
    path = os.path.abspath(path)
    return "\\\\?\\" + path if len(path) >= 248 else path


def mtime(path):
    try:
        return os.path.getmtime(long_path(path))
    except OSError:
        return 0.0


def current_session(files):
    """Most recent main session of the current directory's project.

    Subagent transcripts are not sessions. If the current directory has no
    project folder, falls back to the most recent main session anywhere.
    """
    sub = os.sep + "subagents" + os.sep
    main = [x for x in files if sub not in x]
    slug = re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()).lower()
    here = [x for x in main if os.path.basename(os.path.dirname(x)).lower() == slug]
    return max(here or main or files, key=mtime)


def scan(path):
    """Return a dict with the usage totals of one transcript, or None."""
    reqs = billed = out = peak = cache_read = current = 0
    seen = set()
    try:
        fh = open(long_path(path), "r", encoding="utf-8", errors="replace")
    except OSError:
        return None
    with fh:
        for line in fh:
            if '"usage"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            msg = rec.get("message")
            if not isinstance(msg, dict) or msg.get("role") != "assistant":
                continue
            u = msg.get("usage")
            if not isinstance(u, dict):
                continue
            # one request can be logged as several lines (one per content block)
            rid = rec.get("requestId") or msg.get("id")
            if rid:
                if rid in seen:
                    continue
                seen.add(rid)
            ctx = ((u.get("input_tokens") or 0)
                   + (u.get("cache_creation_input_tokens") or 0)
                   + (u.get("cache_read_input_tokens") or 0))
            if ctx <= 0:
                continue
            reqs += 1
            billed += ctx
            cache_read += u.get("cache_read_input_tokens") or 0
            out += u.get("output_tokens") or 0
            current = ctx
            peak = max(peak, ctx)
    return {"requests": reqs, "input_billed": billed, "cache_read": cache_read,
            "output": out, "context_now": current, "context_peak": peak}


def verdict(r):
    """Marginal cost of carrying on, and whether a fresh session is cheaper."""
    remaining = max(r["requests"] // 2, 20)  # rough guess: half as many requests again
    lines = [f"At this depth, every 10k tokens added to the context now will cost "
             f"~{fmt(10_000 * remaining)} billed tokens by the end of the session "
             f"(assuming {remaining} more requests)."]
    if r["context_now"] > 400_000 or r["requests"] > 300:
        lines.append("VERDICT: expensive session. If the next topic doesn't need this "
                     "history, start a new session: the same work costs a fraction.")
    elif r["context_now"] > 200_000 or r["requests"] > 150:
        lines.append("VERDICT: getting expensive. Consider /compact now, or a new "
                     "session when this topic is done.")
    else:
        lines.append("VERDICT: healthy session.")
    return lines


def report(path, as_json=False):
    """Print the report of one transcript. Returns the exit code."""
    r = scan(path)
    if r is None:
        print(f"cannot read {path}", file=sys.stderr)
        return 1
    if r["requests"] == 0:
        print(f"no usage data in {os.path.basename(path)}", file=sys.stderr)
        return 1
    name = os.path.basename(path)[:8]
    if as_json:
        print(json.dumps({"session": name, **r, "verdict": verdict(r)}, indent=2))
        return 0
    share = 100 * r["cache_read"] / max(r["input_billed"], 1)
    print(f"=== session {name} ===")
    print(f"requests        : {r['requests']}")
    print(f"context now     : {fmt(r['context_now'])} tok   (peak {fmt(r['context_peak'])})")
    print(f"input billed    : {fmt(r['input_billed'])} tok")
    print(f"  of which cache: {fmt(r['cache_read'])} tok ({share:.1f}%)")
    print(f"output          : {fmt(r['output'])} tok")
    print(f"avg per request : {fmt(r['input_billed'] / r['requests'])} tok")
    print()
    for line in verdict(r):
        print(line)
    return 0


def summary(files, top, as_json=False):
    rows = []
    for fp in files:
        r = scan(fp)
        if r and r["requests"]:
            rows.append((r["input_billed"], os.path.basename(fp)[:8], r))
    rows.sort(key=lambda x: x[0], reverse=True)
    total = sum(x[0] for x in rows)
    if as_json:
        print(json.dumps({
            "sessions": len(rows),
            "requests": sum(x[2]["requests"] for x in rows),
            "input_billed": total,
            "output": sum(x[2]["output"] for x in rows),
            "top": [{"session": n, **r} for _, n, r in rows[:top]],
        }, indent=2))
        return
    print(f"=== {len(rows)} sessions | {fmt(sum(x[2]['requests'] for x in rows))} requests ===")
    print(f"input billed total: {fmt(total)} tok")
    print(f"output total      : {fmt(sum(x[2]['output'] for x in rows))} tok")
    acc = 0
    for i, (t, _, _) in enumerate(rows, 1):
        acc += t
        if i in (1, 5, 10, 20):
            print(f"  top {i:2d} sessions = {100 * acc / max(total, 1):4.1f}% of all input")
    print(f"\n=== {top} most expensive ===")
    for t, name, r in rows[:top]:
        print(f"{fmt(t):>15s} tok  {r['requests']:5d} req  peak {fmt(r['context_peak']):>9s}  {name}")


def positive_int(text):
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be a whole number of 1 or more, not {text!r}")
    return n


def main(argv=None):
    p = argparse.ArgumentParser(description="How many tokens a Claude Code session has cost, and why.")
    p.add_argument("--all", action="store_true", help="totals across every project")
    p.add_argument("--top", type=positive_int, help="list the N most expensive sessions")
    p.add_argument("--file", help="path to one .jsonl transcript")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    if a.file:
        return report(a.file, a.json)

    files = glob.glob(os.path.join(projects_dir(), "**", "*.jsonl"), recursive=True)
    if not files:
        print(f"no sessions found in {projects_dir()}")
        return 1
    if a.all or a.top:
        summary(files, a.top or 10, a.json)
    else:
        return report(current_session(files), a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
