# Pricing reference

USD per million tokens, Claude API list prices from
<https://platform.claude.com/docs/en/about-claude/pricing>, checked 2026-11-17.
The same table is the `PRICES` dict in `scripts/esitimaty.py`; edit it there if prices change.

| Model | Input | Output | Cache read |
| --- | --- | --- | --- |
| Fable 5.2 / Mythos 5.2 | $8 | $40 | $0.20 |
| Fable 5.1 / Mythos 5.1 | $10 | $50 | $0.25 |
| Fable 5 / Mythos 5 | $10 | $50 | $1.00 |
| Opus 5.5 | $4 | $20 | $0.20 |
| Opus 5, 4.8, 4.7, 4.6, 4.5 | $5 | $25 | $0.50 |
| Opus 4.1, 4 | $15 | $75 | $1.50 |
| Sonnet 5.5 | $2 | $10 | $0.10 |
| Sonnet 5 | $2 | $10 | $0.20 |
| Sonnet 4.6, 4.5, 4 | $3 | $15 | $0.30 |
| Haiku 5.5 | $0.10 | $0.50 | $0.01 |
| Haiku 4.5 | $1 | $5 | $0.10 |

- **Cache writes**: 5-minute writes cost 1.25× input, 1-hour writes cost 2× input. Claude
  Code mostly writes 1-hour caches, and the logs record which kind each write was.
- **Web searches**: $10 per 1,000 ($0.01 each).
- **Haiku 5.5** costs 5× more on prompts over 100K tokens. The ledger accounts for this.
  A transcript-only estimate uses the base rate.
- **Model ids** in any spelling map to the table: `claude-opus-5-5`,
  `claude-haiku-4-5-20251001`, `us.anthropic.claude-sonnet-4-6`, `opus[1m]`.

## Effort

Effort (`low`, `medium`, `high`, `xhigh`, `max`) has no price of its own. It controls how
many tokens Claude spends on thinking, text and tool calls. Those tokens are counted and
priced like any others, so the cost already includes effort's effect. The script shows the
level (from the main loop's latest `api-request` record) and applies no modifier.

## Fast mode

Fast mode is different: it raises the price per token, to **2× every rate** of the model
(Opus 5.5: $8 in / $40 out per million, against $4 / $20). Each response in the log
records its `speed`. The script prices `fast` responses at 2× and lists them on their own
row, e.g. `Opus 5.5 fast`. With the ledger, the per-model cost is the ledger's own
figure, which already includes fast mode. The price check then shows the gap between
the ledger and the tokens priced at standard rates.

## Ledger vs transcript

Each session log can hold `cost-state` records: Claude Code's own ledger, the same
figures `/cost` shows. It also counts requests that leave no message in the transcript,
such as compaction, title generation and side questions. The ledger restarts at zero when
a session is resumed in a new process, so the script adds up each run.

The script uses the ledger when it counts at least as many tokens as the transcript, and
the transcript otherwise. The price check under the card shows both figures. On real
sessions, the ledger's tokens multiplied by the table above reproduce the ledger's cost
to the cent.
