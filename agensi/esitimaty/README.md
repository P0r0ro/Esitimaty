# Esitimaty

Find out what a piece of Claude Code work took: **time, phases, tokens and cost**, for
this session, any past session, or a whole project.

Ask Claude *"how much did this cost?"*, *"how long did this project take?"* or
*"show my progress"*, and it prints a card like this (full example in
[assets/example-card.txt](assets/example-card.txt)):

```
╭────────────────────────────────────────╮
│ Progress                               │
│ Model                         Opus 5.5 │
│ Effort                          medium │
│  ✓   Research            Done · 4m 10s │
│  ✓   Build              Done · 44m 45s │
│  ✓   Test               Done · 12m 36s │
│  ✓   Ship                 Done · 1m 6s │
│ Time spent                      1h 33m │
│ Claude working                   1h 5m │
│ AI cost (estimate)        about $13.59 │
│ Tokens                           35.6M │
╰────────────────────────────────────────╯
```

## What it reports

- **Model** in use and its price per million tokens
- **Plan** you're on (Pro, Max, Ultra, Team, Enterprise or API) and which limits it has.
  Ultra, for example, has no 5-hour limit, only a weekly one.
- **Effort** level Claude is running at. Effort changes how many tokens Claude uses, not
  their price, so the cost already reflects it.
- **Fast mode**, when it was used: those responses are priced at 2× every rate and listed
  on their own row
- **Phases**: Research → Plan → Build → Test → Ship, with time in each
- **Time spent**, and how much of it **Claude was working**
- **AI cost** at API list prices, split by model (subagents included). This is an
  estimate, not your bill.
- **Tokens**: input, output, cache reads and writes
- **Project totals** and a **per-session list**, to quote what a whole project took

## Install

Unzip into your skills folder so the path is `~/.claude/skills/esitimaty/SKILL.md`
(or `.claude/skills/esitimaty/` inside a project). Requires Python 3.8+. It uses only
the standard library.

## Use

Ask in plain words, or run `/esitimaty` with an optional argument:

| Ask | What you get |
| --- | --- |
| `/esitimaty` | this session |
| `/esitimaty project` | every session in this folder, added up |
| `/esitimaty sessions` | each session listed, with a total |
| `/esitimaty since 2026-11-01` | only work since that date |
| `/esitimaty <session id>` | one past session |
| *"I'm on Ultra"* | the report with `--plan ultra`, when the plan isn't detected |

## Accuracy

Cost comes from Claude Code's own cost ledger in each session log, the same figure
`/cost` shows. Where there's no ledger, the tokens in the transcript are priced at list
prices. On real sessions the two agree to the cent. See
[references/pricing.md](references/pricing.md) and
[references/phases.md](references/phases.md).

## Privacy and safety

The script reads only your local Claude Code logs (`~/.claude/projects/`, or
`$CLAUDE_CONFIG_DIR`), plus the plan type and rate-limit tier from `~/.claude.json`. It
never reads credentials, makes no network requests and writes nothing.

## Want the full feature set? Install the plugin

This skill reports on demand. The **Esitimaty plugin** shows the same card as a live pane
beside the chat, updating while Claude works. It adds a status line, plus context and
plan-limit (5-hour and weekly) bars. Get it from <https://github.com/P0r0ro/Esitimaty>:

```
/plugin install esitimaty --marketplace P0r0ro/Esitimaty
```

MIT licensed.
