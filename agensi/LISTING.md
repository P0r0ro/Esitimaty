# Agensi listing: Esitimaty

Copy for the submission form at <https://www.agensi.io/dashboard/submit>.

**Upload:** `dist/esitimaty.zip`, built by `./package.sh`. It holds one top-level
`esitimaty/` folder with `SKILL.md` at its root.

**Title:** Esitimaty: Claude Code time, token and cost report

**Short description:**
See what your Claude Code work took: time spent, Claude-working time, phases (research,
plan, build, test, ship), tokens and API-price cost by model, for one session or a whole
project. It matches Claude Code's own `/cost` to the cent.

**Long description:**
Esitimaty reads Claude Code's local session logs and prints a progress card, for:
- the current session
- any past session
- every session in a project folder, added up

Use it to quote a client, log what a feature cost, or see where the time went.

- Cost per model, subagents included, from Claude Code's own cost ledger
- Phases worked out from the tools Claude used, with time in each
- Time spent vs time Claude was actually working
- Per-session list with totals, filterable by date, and JSON output
- Read-only, offline, Python standard library only, with no network access and no writes

**Category:** Developer tools / Productivity

**Tags:** claude-code, cost, tokens, time-tracking, pricing, productivity, invoicing

**Compatibility:** Claude Code. It reads Claude Code's session logs, so other agents have
nothing to report on.

**Requirements:** Python 3.8+

**Network access / allowed hosts:** none

**Security notes for review:**
- `scripts/esitimaty.py` only opens files under `~/.claude/projects/` (or
  `$CLAUDE_CONFIG_DIR/projects/`), plus `~/.claude.json`, from which it reads only the
  plan type and rate-limit tier. It never reads credentials.
- The command names in it (`curl`, `git push`, `deploy`…) are regex patterns used to
  sort the shell commands found in logs into phases. Nothing is ever executed.

## Releasing a new version

1. Edit files in `esitimaty/`. Keep the price table in `scripts/esitimaty.py` and
   `references/pricing.md` in step with `../hooks/pricing.ts`.
2. Run `./package.sh`.
3. Upload the new zip as a new version in the Agensi dashboard.
