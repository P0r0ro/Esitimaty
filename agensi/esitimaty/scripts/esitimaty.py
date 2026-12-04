#!/usr/bin/env python3
"""Esitimaty: report what a Claude Code session or project took.

Reads Claude Code's own session logs (~/.claude/projects/<project>/<session>.jsonl)
and prints the model(s) used, the phases the work went through, time spent,
Claude-working time, tokens, and the cost at API list prices.

Read-only: it reads local log files, plus only the plan type and rate-limit tier
from ~/.claude.json (never credentials). No network access, no writes.
Standard library only (Python 3.8+).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------
# Prices: USD per million tokens, Claude API list prices
# (https://platform.claude.com/docs/en/about-claude/pricing, checked 2026-11-17).
# Cache writes: 5-minute writes cost 1.25x input, 1-hour writes 2x input.
# Edit this table if prices change.
# --------------------------------------------------------------------------
def _r(name, inp, out, cache_read):
    return {"name": name, "input": inp, "output": out, "cache_read": cache_read}


PRICES = {
    "fable-5-2": _r("Fable 5.2", 8, 40, 0.2),
    "mythos-5-2": _r("Mythos 5.2", 8, 40, 0.2),
    "fable-5-1": _r("Fable 5.1", 10, 50, 0.25),
    "mythos-5-1": _r("Mythos 5.1", 10, 50, 0.25),
    "fable-5": _r("Fable 5", 10, 50, 1),
    "mythos-5": _r("Mythos 5", 10, 50, 1),
    "opus-5-5": _r("Opus 5.5", 4, 20, 0.2),
    "opus-5": _r("Opus 5", 5, 25, 0.5),
    "opus-4-8": _r("Opus 4.8", 5, 25, 0.5),
    "opus-4-7": _r("Opus 4.7", 5, 25, 0.5),
    "opus-4-6": _r("Opus 4.6", 5, 25, 0.5),
    "opus-4-5": _r("Opus 4.5", 5, 25, 0.5),
    "opus-4-1": _r("Opus 4.1", 15, 75, 1.5),
    "opus-4": _r("Opus 4", 15, 75, 1.5),
    "sonnet-5-5": _r("Sonnet 5.5", 2, 10, 0.1),
    "sonnet-5": _r("Sonnet 5", 2, 10, 0.2),
    "sonnet-4-6": _r("Sonnet 4.6", 3, 15, 0.3),
    "sonnet-4-5": _r("Sonnet 4.5", 3, 15, 0.3),
    "sonnet-4": _r("Sonnet 4", 3, 15, 0.3),
    "haiku-5-5": _r("Haiku 5.5", 0.1, 0.5, 0.01),
    "haiku-4-5": _r("Haiku 4.5", 1, 5, 0.1),
}
WEB_SEARCH_USD = 0.01  # $10 per 1,000 searches

# Effort (low ... max) changes how many tokens Claude spends, not the price of a
# token, so it needs no price modifier: its tokens are already in the cost.
EFFORT_NOTE = "Sets how many tokens Claude spends, not their price. They are already in the cost."

# Fast mode: faster output at premium prices, 2x every rate (pricing page: Opus 5.5
# $8 in / $40 out against $4 / $20). Logs mark each response's `speed`; fast tokens
# are kept under the model id with FAST_SUFFIX and priced at fast rates.
FAST_MULTIPLIER = 2
FAST_SUFFIX = "@fast"

# --------------------------------------------------------------------------
# Plans and the usage limits each has (claude.com/pricing and the support article
# "Use Claude Code with your Pro, Max, or Ultra plan", checked 2026-12-04).
# fiveHour / weekly: True, False, or None (unknown: no published figure).
# --------------------------------------------------------------------------
PLANS = {
    "free": {"name": "Free", "summary": "limited usage every 5 hours and every week", "five_hour": True, "weekly": True},
    "pro": {"name": "Pro", "summary": "5-hour and weekly limits (1x baseline)", "five_hour": True, "weekly": True},
    "max": {"name": "Max", "summary": "5x Pro every 5 hours and every week", "five_hour": True, "weekly": True, "fable_weekly": True},
    "ultra": {"name": "Ultra", "summary": "10x Pro every week, no 5-hour limit", "five_hour": False, "weekly": True, "fable_weekly": True},
    "team": {"name": "Team", "summary": "per-seat limits set by the seat type", "five_hour": None, "weekly": None},
    "enterprise": {"name": "Enterprise", "summary": "usage at API rates, admin spend limits", "five_hour": None, "weekly": None},
    "api": {"name": "API", "summary": "billed per token, no plan limits", "five_hour": False, "weekly": False},
    "custom": {"name": "Custom", "summary": "limits as Claude Code reports them", "five_hour": None, "weekly": None},
}


def plan_of_account(a):
    """The plan from Claude Code's account record. Max and Ultra are both
    `claude_max`: the rate-limit tier tells them apart (Ultra is `max_20x`)."""
    if not isinstance(a, dict):
        return None
    kind = str(a.get("organizationType") or "").lower()
    tier = f"{a.get('userRateLimitTier') or ''} {a.get('organizationRateLimitTier') or ''}".lower()
    if "enterprise" in kind:
        return "enterprise"
    if "team" in kind:
        return "team"
    if "ultra" in kind or "max_20x" in tier or "ultra" in tier:
        return "ultra"
    if "max" in kind or "max" in tier:
        return "max"
    if "pro" in kind or re.search(r"\bdefault_claude_ai\b", tier):
        return "pro"
    if "free" in kind or "zero" in tier:
        return "free"
    return None


def detect_plan():
    """Read ONLY the plan fields of the account record in Claude Code's global
    config (~/.claude.json, or $CLAUDE_CONFIG_DIR/.claude.json). No credentials."""
    base = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home())
    try:
        with open(Path(base) / ".claude.json", encoding="utf-8") as f:
            account = (json.load(f) or {}).get("oauthAccount")
    except (OSError, ValueError):
        return None
    return plan_of_account(account)


def plan_limits_line(pid):
    p = PLANS[pid]
    if pid == "api":
        return "no plan limits"
    if p["five_hour"] is None:
        return "as Claude Code reports them"
    # Only the limits that apply; a missing one (Ultra's 5-hour) is in the summary.
    parts = []
    if p["five_hour"]:
        parts.append("5-hour")
    if p["weekly"]:
        parts.append("weekly")
    if p.get("fable_weekly"):
        parts.append("Fable weekly")
    return " · ".join(parts)


_MODEL_RE = re.compile(r"(fable|mythos|opus|sonnet|haiku)[-\s_]?(\d)(?:[-.](\d{1,2})(?!\d))?", re.I)


def model_key(model: str):
    m = _MODEL_RE.search(model or "")
    if not m:
        return None
    fam = m.group(1).lower()
    key = f"{fam}-{m.group(2)}-{m.group(3)}" if m.group(3) else f"{fam}-{m.group(2)}"
    return key if key in PRICES else None


def display_name(model: str) -> str:
    k = model_key(model)
    fast = (model or "").endswith(FAST_SUFFIX)
    name = PRICES[k]["name"] if k else re.sub(r"^claude-", "", (model or "unknown").replace(FAST_SUFFIX, ""))
    return f"{name} fast" if fast else name


def cost_of(model: str, t: dict):
    if t.get("usd") is not None:  # Claude Code's own figure (the ledger): use it as is
        return t["usd"]
    k = model_key(model)
    if not k:
        return None
    r = PRICES[k]
    return (
        t["input"] * r["input"]
        + t["output"] * r["output"]
        + t["cache_read"] * r["cache_read"]
        + t["cache_write_5m"] * r["input"] * 1.25
        + t["cache_write_1h"] * r["input"] * 2
    ) / 1_000_000 * (FAST_MULTIPLIER if model.endswith(FAST_SUFFIX) else 1) + t["web_searches"] * WEB_SEARCH_USD


# --------------------------------------------------------------------------
# Phases: which phase of a project a tool call belongs to.
# --------------------------------------------------------------------------
PHASES = ["research", "plan", "build", "test", "ship"]
RESEARCH_TOOLS = {"Read", "Grep", "Glob", "LS", "WebFetch", "WebSearch", "ToolSearch", "Skill",
                  "NotebookRead", "ListMcpResourcesTool", "ReadMcpResourceTool"}
PLAN_TOOLS = {"EnterPlanMode", "ExitPlanMode", "TodoWrite", "AskUserQuestion"}
BUILD_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHIP_TOOLS = {"Artifact"}
READ_ONLY = set("""ls cat head tail less more grep egrep rg ag find fd tree wc file stat which whereis
type pwd echo printf du df ps top env printenv date uname whoami id realpath dirname basename readlink
diff cmp jq yq sort uniq cut tr column xxd hexdump strings objdump readelf nm ldd curl wget man tldr
journalctl lsblk lscpu free uptime cd true test [""".split())
READ_ONLY_SUB = {
    "git": re.compile(r"^(status|log|diff|show|blame|branch|remote|ls-files|ls-tree|rev-parse|describe|shortlog|reflog|config\s+--get|tag\s*$|tag\s+-l|fetch)\b"),
    "gh": re.compile(r"^(issue|pr|repo|release|run|workflow)\s+(view|list|status|diff|checks)\b|^(auth\s+status|api\s+(?!-X))"),
    "docker": re.compile(r"^(ps|images|logs|inspect|info|version)\b"),
    "kubectl": re.compile(r"^(get|describe|logs|top|version|config\s+view)\b"),
    "systemctl": re.compile(r"^(status|list-units|is-active|is-enabled|cat)\b"),
    "npm": re.compile(r"^(ls|list|view|info|outdated|search|explain|why)\b"),
    "pnpm": re.compile(r"^(ls|list|why|outdated)\b"),
    "pip": re.compile(r"^(show|list|freeze|search)\b"),
    "pip3": re.compile(r"^(show|list|freeze|search)\b"),
    "cargo": re.compile(r"^(tree|metadata|search)\b"),
    "sed": re.compile(r"^-n\b"),
}
SHIP_CMD = re.compile(r"\b(git\s+(commit|push|tag\s+-a|merge)|gh\s+(pr\s+(create|merge)|release\s+create|repo\s+create)|(npm|yarn|pnpm)\s+publish|cargo\s+publish|twine\s+upload|docker\s+push|kubectl\s+apply|helm\s+(install|upgrade)|terraform\s+apply|vercel|netlify\s+deploy|fly\s+deploy|firebase\s+deploy|butler\s+push|steamcmd|deploy)\b")
TEST_CMD = re.compile(r"\b(test|tests|pytest|jest|vitest|mocha|rspec|phpunit|ctest|tox|nox|lint|eslint|ruff|flake8|pylint|mypy|pyright|tsc|clippy|shellcheck|hadolint|validate|verify|typecheck|type-check|check|build|compile|make|ninja|cmake|gradle|gradlew|mvn|msbuild|xcodebuild|go\s+vet|bench|benchmark|coverage)\b")


def _segment_read_only(seg: str) -> bool:
    words = re.sub(r"^(sudo\s+|[A-Z_][A-Z0-9_]*=\S*\s+)+", "", seg.strip()).split()
    head = re.sub(r"^.*/", "", words[0]) if words else ""
    if not head:
        return True
    sub = READ_ONLY_SUB.get(head)
    if sub:
        return bool(sub.search(" ".join(words[1:])))
    return head in READ_ONLY


def phase_of_command(cmd: str) -> str:
    if SHIP_CMD.search(cmd):
        return "ship"
    if all(_segment_read_only(s) for s in re.split(r"&&|\|\||;|\||\n", cmd)):
        return "research"
    if TEST_CMD.search(cmd):
        return "test"
    return "build"


def phase_of(tool: str, inp: dict):
    if tool in RESEARCH_TOOLS:
        return "research"
    if tool in PLAN_TOOLS:
        return "plan"
    if tool in BUILD_TOOLS:
        return "build"
    if tool in SHIP_TOOLS:
        return "ship"
    if tool == "Bash" and isinstance(inp.get("command"), str):
        return phase_of_command(inp["command"])
    if tool in ("Agent", "Task"):
        kind = str(inp.get("subagent_type") or "").lower()
        if kind == "explore" or "guide" in kind or "research" in kind:
            return "research"
        if kind == "plan":
            return "plan"
        return None
    if tool.startswith("mcp__"):
        n = tool.lower()
        if re.search(r"(deploy|publish|release|push|merge)", n):
            return "ship"
        if re.search(r"(search|list|get|read|fetch|query|find|describe|show|status|view)", n):
            return "research"
        if re.search(r"(create|update|write|edit|generate|add|set|upload|delete|remove|run|exec)", n):
            return "build"
    return None


# --------------------------------------------------------------------------
# Reading logs
# --------------------------------------------------------------------------
def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def project_dir_for(cwd: str) -> Path:
    return config_dir() / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd)


def ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def read_jsonl(path: Path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def empty_tokens():
    return {"input": 0, "output": 0, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0, "web_searches": 0}


def add_usage(acc: dict, u: dict):
    acc["input"] += u.get("input_tokens") or 0
    acc["output"] += u.get("output_tokens") or 0
    acc["cache_read"] += u.get("cache_read_input_tokens") or 0
    cc = u.get("cache_creation") or {}
    w5 = cc.get("ephemeral_5m_input_tokens")
    w1 = cc.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        # Older logs: no split. Claude Code caches for an hour, so price at the 1h rate.
        w1 = u.get("cache_creation_input_tokens") or 0
    acc["cache_write_5m"] += w5 or 0
    acc["cache_write_1h"] += w1 or 0
    stu = u.get("server_tool_use") or {}
    acc["web_searches"] += stu.get("web_search_requests") or 0


def is_prompt(rec) -> bool:
    """A message the person typed (not a tool result or injected meta)."""
    if rec.get("type") != "user" or rec.get("isMeta") or rec.get("isSidechain"):
        return False
    c = (rec.get("message") or {}).get("content")
    if isinstance(c, str):
        return not c.startswith("<local-command") and not c.startswith("<command-")
    if isinstance(c, list):
        return any(b.get("type") == "text" for b in c if isinstance(b, dict)) and not any(
            b.get("type") == "tool_result" for b in c if isinstance(b, dict))
    return False


def analyze_session(path: Path, idle_cap: float):
    records = list(read_jsonl(path))
    sub_files = sorted((path.parent / path.stem / "subagents").glob("*.jsonl"))

    usage_by_msg = {}  # message id -> (model, usage); last record wins (final counts)
    tool_events = []   # (time, phase)
    stamps = []
    prompts = []
    title = None
    ledger_runs = []
    prev_state = None
    last_model = None
    last_ctx = 0
    last_effort = None  # effort of the main loop's latest request; "" = none named
    last_fast = None    # whether the main loop's latest response ran in fast mode
    fast_msgs = set()   # ids of responses that ran in fast mode

    for rec in records:
        t = ts(rec.get("timestamp") or "")
        typ = rec.get("type")
        if typ == "ai-title":
            title = rec.get("aiTitle") or title
        if typ == "cost-state" and isinstance(rec.get("totalCostUSD"), (int, float)):
            # Claude Code's own ledger. It restarts at zero in a new process, so a
            # drop means a new run of the session: bank the previous run's totals.
            if prev_state and rec["totalCostUSD"] < prev_state["totalCostUSD"]:
                ledger_runs.append(prev_state)
            prev_state = rec
        if typ == "api-request" and rec.get("querySource") == "repl_main_thread":
            params = rec.get("params") or {}
            e = (params.get("output_config") or {}).get("effort")
            last_effort = e if isinstance(e, str) else (f"{e} tokens" if isinstance(e, (int, float)) else "")
        if t is None:
            continue
        if typ in ("user", "assistant"):
            stamps.append(t)
        if is_prompt(rec):
            prompts.append(t)
        if typ == "assistant":
            msg = rec.get("message") or {}
            model = msg.get("model") or ""
            if msg.get("id") and isinstance(msg.get("usage"), dict) and model != "<synthetic>":
                is_fast = msg["usage"].get("speed") == "fast"
                if is_fast:
                    fast_msgs.add(msg["id"])
                usage_by_msg[msg["id"]] = (model + FAST_SUFFIX if is_fast else model, msg["usage"])
                if not rec.get("isSidechain"):
                    last_fast = is_fast
                    last_model = model
                    u = msg["usage"]
                    last_ctx = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (
                        u.get("cache_creation_input_tokens") or 0)
            for b in msg.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    ph = phase_of(b.get("name") or "", b.get("input") or {})
                    if ph:
                        tool_events.append((t, ph))

    for sf in sub_files:
        for rec in read_jsonl(sf):
            if rec.get("type") != "assistant":
                continue
            msg = rec.get("message") or {}
            if msg.get("id") and isinstance(msg.get("usage"), dict) and msg.get("model") != "<synthetic>":
                m = msg.get("model") or ""
                is_fast = msg["usage"].get("speed") == "fast"
                if is_fast:
                    fast_msgs.add("sub:" + msg["id"])
                usage_by_msg["sub:" + msg["id"]] = (m + FAST_SUFFIX if is_fast else m, msg["usage"])

    by_model = {}
    for model, u in usage_by_msg.values():
        add_usage(by_model.setdefault(model, empty_tokens()), u)

    # Prefer the ledger: it also counts requests the transcript has no message for
    # (compaction, titles, side questions). Fall back to the transcript when the
    # ledger is missing or counts less (e.g. a run that never wrote its ledger).
    if prev_state:
        ledger_runs.append(prev_state)
    recorded_cost = sum(r["totalCostUSD"] for r in ledger_runs) if ledger_runs else None
    ledger = {}
    for r in ledger_runs:
        for model, u in (r.get("modelUsage") or {}).items():
            acc = ledger.setdefault(model, empty_tokens())
            acc["input"] += u.get("inputTokens") or 0
            acc["output"] += u.get("outputTokens") or 0
            acc["cache_read"] += u.get("cacheReadInputTokens") or 0
            w5 = u.get("cacheCreationEphemeral5mInputTokens")
            w1 = u.get("cacheCreationEphemeral1hInputTokens")
            if w5 is None and w1 is None:
                w1 = u.get("cacheCreationInputTokens") or 0
            acc["cache_write_5m"] += w5 or 0
            acc["cache_write_1h"] += w1 or 0
            acc["web_searches"] += u.get("webSearchRequests") or 0
            if isinstance(u.get("costUSD"), (int, float)):
                # The ledger's own cost: fast mode and long-prompt rates included.
                acc["usd"] = (acc.get("usd") or 0) + u["costUSD"]
    source = "transcript"
    if ledger and sum(tok_total(t) for t in ledger.values()) >= sum(tok_total(t) for t in by_model.values()):
        by_model, source = ledger, "ledger"

    stamps.sort()
    prompts.sort()
    # Time spent: the span of activity, with idle gaps longer than idle_cap left out.
    open_time = 0.0
    for a, b in zip(stamps, stamps[1:]):
        gap = b - a
        open_time += gap if gap <= idle_cap else 0
    # Claude working: from each prompt to the last activity before the next prompt.
    turns = []
    for i, p in enumerate(prompts):
        nxt = prompts[i + 1] if i + 1 < len(prompts) else float("inf")
        inside = [s for s in stamps if p <= s < nxt]
        end = inside[-1] if inside else p
        # Stop the turn at the first long silence (the person stepped away mid-turn).
        prev = p
        for s in inside:
            if s - prev > idle_cap:
                end = prev
                break
            prev = s
        turns.append((p, end))
    working = sum(e - s for s, e in turns)

    # Phases: time goes to the phase under way until the next one starts, within each turn.
    phase_time = {p: 0.0 for p in PHASES}
    tool_events.sort()
    for s, e in turns:
        evs = [(t, ph) for t, ph in tool_events if s <= t <= e]
        for i, (t, ph) in enumerate(evs):
            until = evs[i + 1][0] if i + 1 < len(evs) else e
            phase_time[ph] += max(0.0, until - t)

    return {
        "session": path.stem,
        "title": title,
        "start": stamps[0] if stamps else None,
        "end": stamps[-1] if stamps else None,
        "time_spent": open_time,
        "working": working,
        "phases": phase_time,
        "by_model": by_model,
        "model": last_model,
        "context_tokens": last_ctx,
        "effort": last_effort,
        "fast": last_fast,
        "fast_responses": len(fast_msgs),
        "responses": len(usage_by_msg),
        "recorded_cost": recorded_cost,
        "source": source,
        "subagent_logs": len(sub_files),
    }


def totals(sessions):
    out = {"time_spent": 0.0, "working": 0.0, "phases": {p: 0.0 for p in PHASES}, "by_model": {}}
    for s in sessions:
        out["time_spent"] += s["time_spent"]
        out["working"] += s["working"]
        for p in PHASES:
            out["phases"][p] += s["phases"][p]
        for m, t in s["by_model"].items():
            acc = out["by_model"].setdefault(m, empty_tokens())
            for k in empty_tokens():
                acc[k] += t[k]
            # A figure from the ledger stays one: the rest are priced from tokens.
            c = cost_of(m, t)
            if c is not None:
                acc["usd"] = (acc.get("usd") or 0) + c
    return out


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------
def fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    return f"{m}m {s}s"


def fmt_tok(n: float) -> str:
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return f"{v:.1f}{suf}".replace(".0" + suf, suf)
    return str(int(n))


def fmt_usd(x: float) -> str:
    return f"${x:,.2f}" if x >= 0.01 or x == 0 else f"${x:.4f}"


def tok_total(t):
    return t["input"] + t["output"] + t["cache_read"] + t["cache_write_5m"] + t["cache_write_1h"]


def summarize(agg):
    rows, total_cost, unpriced = [], 0.0, []
    for m, t in sorted(agg["by_model"].items(), key=lambda kv: -tok_total(kv[1])):
        c = cost_of(m, t)
        if c is None:
            unpriced.append(m)
        else:
            total_cost += c
        rows.append((display_name(m), t, c))
    all_t = empty_tokens()
    for t in agg["by_model"].values():
        for k in all_t:
            all_t[k] += t[k]
    all_t.pop("usd", None)
    return rows, total_cost, unpriced, all_t


def render(title, agg, extra_lines=()):
    rows, cost, unpriced, all_t = summarize(agg)
    w = 40
    out = [f"╭{'─' * w}╮"]

    def line(left, right=""):
        pad = w - 2 - len(left) - len(right)
        out.append(f"│ {left}{' ' * max(1, pad)}{right} │" if pad >= 1 else f"│ {(left + ' ' + right)[:w - 2]:<{w - 2}} │")

    line(title[: w - 2])
    for el in extra_lines:
        line(*el)
    line("")
    names = {"research": "Research", "plan": "Plan", "build": "Build", "test": "Test", "ship": "Ship"}
    for i, p in enumerate(PHASES):
        sec = agg["phases"][p]
        line(f" {'✓' if sec > 0 else '○'}   {names[p]}", f"Done · {fmt_dur(sec)}" if sec > 0 else "—")
        if i < len(PHASES) - 1:
            line(" │")
    line("")
    line("Time spent", fmt_dur(agg["time_spent"]))
    line("Claude working", fmt_dur(agg["working"]))
    line("AI cost (estimate)", f"about {fmt_usd(cost)}")
    line("At API list prices, not your bill.")
    line("Tokens", fmt_tok(tok_total(all_t)))
    cw = all_t["cache_write_5m"] + all_t["cache_write_1h"]
    line(f"in {fmt_tok(all_t['input'])} · out {fmt_tok(all_t['output'])} · cache {fmt_tok(all_t['cache_read'] + cw)}")
    if len(rows) > 1:
        line("By model")
        for name, t, c in rows:
            line(name, f"{fmt_tok(tok_total(t))} {fmt_usd(c) if c is not None else 'no price'}")
    if unpriced:
        line("No price for: " + ", ".join(display_name(m) for m in unpriced))
    out.append(f"╰{'─' * w}╯")
    return "\n".join(out)


def to_json(sessions, agg):
    rows, cost, unpriced, all_t = summarize(agg)
    return {
        "sessions": [
            {
                "id": s["session"],
                "title": s["title"],
                "start": datetime.fromtimestamp(s["start"]).isoformat() if s["start"] else None,
                "time_spent_s": round(s["time_spent"]),
                "working_s": round(s["working"]),
                "cost_usd": round(summarize(s)[1], 4),
                "recorded_cost_usd": s["recorded_cost"],
                "token_source": s["source"],
                "tokens": tok_total(summarize(s)[3]),
                "model": s["model"],
                "context_tokens": s["context_tokens"],
                "effort": s["effort"],
                "fast_mode": s["fast"],
                "fast_responses": s["fast_responses"],
            }
            for s in sessions
        ],
        "total": {
            "time_spent_s": round(agg["time_spent"]),
            "working_s": round(agg["working"]),
            "phases_s": {p: round(v) for p, v in agg["phases"].items()},
            "cost_usd": round(cost, 4),
            "tokens": all_t,
            "by_model": [{"model": n, "tokens": tok_total(t), "cost_usd": None if c is None else round(c, 4)} for n, t, c in rows],
            "unpriced_models": unpriced,
        },
    }


# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Report time, phases, tokens and API-price cost of Claude Code sessions.")
    ap.add_argument("--cwd", default=os.getcwd(), help="project folder (default: current directory)")
    ap.add_argument("--session", help="session ID, or 'latest' (default)")
    ap.add_argument("--project", action="store_true", help="add up every session of the project")
    ap.add_argument("--sessions", action="store_true", help="list every session of the project with its numbers")
    ap.add_argument("--since", help="only sessions that started on/after this date (YYYY-MM-DD)")
    ap.add_argument("--idle-cap", type=float, default=30, help="minutes of silence treated as a break (default 30)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of the card")
    ap.add_argument("--plan", choices=sorted(PLANS), help="the Claude plan, when it can't be detected (pro, max, ultra, ...)")
    a = ap.parse_args(argv)

    pdir = project_dir_for(os.path.abspath(a.cwd))
    files = sorted(pdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if pdir.is_dir() else []
    if not files:
        print(f"No Claude Code sessions found for {a.cwd} (looked in {pdir}).", file=sys.stderr)
        return 1

    cap = a.idle_cap * 60
    if a.project or a.sessions:
        sessions = [analyze_session(f, cap) for f in files]
        if a.since:
            cut = datetime.fromisoformat(a.since).timestamp()
            sessions = [s for s in sessions if s["start"] and s["start"] >= cut]
        sessions = [s for s in sessions if s["start"]]
        sessions.sort(key=lambda s: s["start"])
        title = f"Project · {len(sessions)} session{'' if len(sessions) == 1 else 's'}"
    else:
        if a.session and a.session != "latest":
            match = [f for f in files if f.stem.startswith(a.session)]
            if not match:
                print(f"No session {a.session} in {pdir}.", file=sys.stderr)
                return 1
            target = match[0]
        else:
            target = files[-1]
        sessions = [analyze_session(target, cap)]
        title = "Progress"

    agg = totals(sessions)
    plan_id, plan_source = (a.plan, "set with --plan") if a.plan else (detect_plan(), "from your Claude account")
    if plan_id is None:
        plan_id, plan_source = None, "not detected"
    if a.json:
        out = to_json(sessions, agg)
        out["plan"] = None if plan_id is None else {
            "id": plan_id, "name": PLANS[plan_id]["name"], "summary": PLANS[plan_id]["summary"],
            "source": plan_source, "five_hour_limit": PLANS[plan_id]["five_hour"],
            "weekly_limit": PLANS[plan_id]["weekly"], "fable_weekly_limit": bool(PLANS[plan_id].get("fable_weekly")),
        }
        print(json.dumps(out, indent=2))
        return 0

    extra = []
    plan_rows = [] if not plan_id else [
        ("Plan", PLANS[plan_id]["name"]),
        (PLANS[plan_id]["summary"][:38],),
        ("Limits", plan_limits_line(plan_id)),
    ]
    if len(sessions) != 1:
        extra += plan_rows
    if len(sessions) == 1:
        s = sessions[0]
        if s["model"]:
            k = model_key(s["model"])
            extra.append(("Model", display_name(s["model"])))
            if k:
                r = PRICES[k]
                if s["fast"]:
                    r = {key: (v * FAST_MULTIPLIER if isinstance(v, (int, float)) else v) for key, v in r.items()}
                extra.append((f"${r['input']:g} in · ${r['output']:g} out · ${r['cache_read']:g} cache / 1M",))
        extra += plan_rows
        if s["fast_responses"]:
            extra.append(("Fast mode", f"{'on' if s['fast'] else 'off'} · {FAST_MULTIPLIER}× rates"))
            extra.append((f"{s['fast_responses']} of {s['responses']} responses ran fast",))
        if s["effort"] is not None:
            extra.append(("Effort", s["effort"] or "model default"))
            # The card is 38 characters wide: the note on two lines.
            extra.append(("Sets how many tokens Claude spends,",))
            extra.append(("not their price. Already in the cost.",))
        if s["context_tokens"]:
            extra.append(("Context in use", fmt_tok(s["context_tokens"])))
    print(render(title, agg, extra))

    if a.sessions:
        print()
        print(f"{'Started':<17} {'Session':<10} {'Open':>8} {'Working':>8} {'Cost':>10} {'Tokens':>8}  Title")
        for s in sessions:
            _, c, _, t = summarize(s)
            start = datetime.fromtimestamp(s["start"]).strftime("%Y-%m-%d %H:%M")
            print(f"{start:<17} {s['session'][:8]:<10} {fmt_dur(s['time_spent']):>8} {fmt_dur(s['working']):>8} "
                  f"{fmt_usd(c):>10} {fmt_tok(tok_total(t)):>8}  {(s['title'] or '')[:40]}")
    if len(sessions) == 1 and sessions[0]["recorded_cost"] is not None:
        s = sessions[0]
        # The tokens re-priced from the table alone, whatever figure the card uses.
        listed = sum(cost_of(m, {k: v for k, v in t.items() if k != "usd"}) or 0 for m, t in s["by_model"].items())
        note = "" if abs(listed - s["recorded_cost"]) < 0.01 else (
            " The gap is fast mode, long-prompt or search fees the ledger counts." if s["source"] == "ledger"
            else " The gap is requests the transcript has no message for.")
        print(f"Price check: Claude Code's ledger says {fmt_usd(s['recorded_cost'])}; "
              f"tokens x list prices = {fmt_usd(listed)} (tokens from the {s['source']}).{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
