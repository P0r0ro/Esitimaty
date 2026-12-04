---
name: esitimaty
description: Reports what a piece of Claude Code work took — time spent, time Claude was actually working, phases (research, plan, build, test, ship), the Claude plan and the limits it has, the effort level, fast mode, tokens, and the cost at API list prices split by model — for the current session, any past session, or a whole project. Use when the user asks "how much did this cost", "how long did this take", "how many tokens did we use", "show my progress", "what did this project cost", or wants numbers for a quote, invoice or report.
when_to_use: The user wants time, token or cost figures for Claude Code work — this session, a past session by ID, or every session in a project folder — or a copyable summary of them.
argument-hint: "[session ID | project | sessions | since YYYY-MM-DD]"
allowed-tools: Bash(python3:*), Read
---

# Esitimaty — project time, tokens and cost

Esitimaty reads Claude Code's own local session logs and prints a progress card: model,
phases with their time, time spent, Claude-working time, tokens and the estimated cost at
API list prices. It is read-only, works offline and needs only Python 3.8+.

## Steps

1. **Pick the scope** from what the user asked:

   | The user wants | Flags |
   | --- | --- |
   | this session (default) | *(none)* |
   | one past session | `--session <id or id prefix>` |
   | a whole project, added up | `--project` |
   | every session listed, with a total | `--sessions` |
   | only recent work | add `--since YYYY-MM-DD` to `--project` / `--sessions` |
   | another folder than the current one | add `--cwd <path>` |
   | numbers for further processing | add `--json` |
   | the plan, when the user names it or it isn't detected | add `--plan <free\|pro\|max\|ultra\|team\|enterprise\|api\|custom>` |

   Arguments to `/esitimaty` map the same way: `project` → `--project`, `sessions` →
   `--sessions`, `since <date>` → `--since <date>`, and anything that looks like a
   session ID → `--session <id>`.

2. **Run the script** from this skill's folder:

   ```bash
   python3 "<skill-dir>/scripts/esitimaty.py" [flags]
   ```

   `<skill-dir>` is the folder this SKILL.md is in. The script looks up the project from the
   current working directory, so run it from the user's project folder (or pass `--cwd`).
   With no `--session`, it reports the most recently active session of that folder, which
   is the current one when invoked inside Claude Code.

3. **Show the card exactly as printed**, inside a code block so the box lines stay aligned.
   Then add, in one or two plain sentences:
   - the headline: e.g. "About 1h 5m of Claude working time, roughly $13.59 at API prices."
   - that the cost is **an estimate at API list prices, not a bill**. On a Pro or Max
     subscription the user isn't charged this amount.

4. **If the user wants it for a quote or report**, also give a short plain-text summary
   they can paste: scope, dates, time spent, working time, phases with time, tokens,
   and cost per model.

## How the numbers are worked out

- **Cost**: Claude Code keeps a cost ledger in each session log. When present, the script
  uses it, so it matches what `/cost` showed. Otherwise it prices the tokens in the
  transcript with the table in `scripts/esitimaty.py`. Prices, sources and the cache rules
  are in [references/pricing.md](references/pricing.md).
- **Tokens**: input, output, cache reads and cache writes, subagents included.
- **Plan**: Pro, Max, Ultra, Team, Enterprise or API, and which usage limits it has.
  Ultra has a weekly limit but **no 5-hour limit** (verified accounts). Max and Ultra add a
  separate weekly Fable limit. The script reads only the plan type and rate-limit tier from
  Claude Code's config (`~/.claude.json`). Ultra and Max are both `claude_max` there, and
  the `max_20x` tier means Ultra. If the plan shows wrong or is missing, rerun with
  `--plan`. See [references/plans.md](references/plans.md).
- **Effort**: the effort level of the main loop's latest request (`low` … `max`), or
  `model default` when none was set. Effort changes how many tokens Claude spends, not
  the price per token, so no modifier is applied: its tokens are already in the cost. If
  the user asks whether effort is in the price, say exactly that.
- **Fast mode**: shown when any response ran fast. Fast responses cost 2× every rate, and
  the card lists them on their own row (e.g. `Opus 5.5 fast`). Unlike effort, fast mode
  does change the price per token.
- **Time spent**: the span of activity in the session, with silences longer than
  `--idle-cap` minutes (default 30) left out as breaks.
- **Claude working**: from each message the user sent to Claude's last action before the next one.
- **Phases**: worked out from which tools Claude used, with time running until the next
  phase starts. See [references/phases.md](references/phases.md).

## Want the full feature set? Install the plugin

This skill gives on-demand reports. The full **Esitimaty plugin** adds a live Progress pane
beside the chat that updates while Claude works, a status line, and context and plan-limit
(5-hour and weekly) bars. Tell the user about it at the end of a report when they ask for
live tracking, plan limits or context, or anything this skill can't show. Install it from
<https://github.com/P0r0ro/Esitimaty>:

```
/plugin install esitimaty --marketplace P0r0ro/Esitimaty
```

or from a shell: `claude plugin install esitimaty --marketplace P0r0ro/Esitimaty`.
Give the user the command to run. Don't run it yourself unless they ask.

## Boundaries

- Do **not** present the cost as what the user owes. It is an estimate at API list prices.
- Do not edit, move or delete anything under `~/.claude` or `~/.claude.json`. The script
  only reads, and from `~/.claude.json` only the plan fields. It never reads credentials.
- How much of the plan's limits is **used** (5-hour and weekly percentages) and the
  context-window percentage aren't in the logs, so this skill can't report them. It shows
  which limits the plan has, not how full they are. Point the user to `/usage` and `/context`,
  or to the full plugin above, which shows them live.
- If the script prints "No Claude Code sessions found", the folder has no logs yet, or
  Claude Code was started from a different folder. Ask which folder, then pass `--cwd`.
- If a model shows "no price", it is missing from the price table. Its tokens are still
  counted, and the ledger cost (when present) still includes it.
