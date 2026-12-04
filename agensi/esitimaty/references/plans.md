# Plans and their limits

From <https://claude.com/pricing> and Anthropic's article "Use Claude Code with your Pro,
Max, or Ultra plan", checked 2026-12-04. The same table is `PLANS` in
`scripts/esitimaty.py`.

| Plan | 5-hour session limit | Weekly limit | Notes |
| --- | --- | --- | --- |
| Free | limited | limited | no Claude Code |
| Pro | yes (1×) | yes (1×) | the baseline |
| Max | yes (5× Pro) | yes (5× Pro) | plus a separate weekly Fable limit |
| Ultra | **none** | yes (10× Pro) | plus a separate weekly Fable limit. No 5-hour limit for verified accounts; an unverified one may have a temporary one. |
| Team | per seat | per seat | standard seat: more than Pro. Premium seat: 5× a standard seat. |
| Enterprise | — | — | seat price plus usage at API rates. Admins set spend limits. |
| API key | — | — | billed per token, no plan limits |
| Custom | — | — | `--plan custom`: a plan with its own limits |

Claude Code shares these limits with the Claude apps: chat and coding draw from the same
allowance.

## How the plan is found

1. `--plan <name>`, when given.
2. Otherwise the account record in Claude Code's global config, `~/.claude.json`
   (or `$CLAUDE_CONFIG_DIR/.claude.json`). Only `oauthAccount.organizationType`,
   `organizationRateLimitTier` and `userRateLimitTier` are used:

   | organizationType | rate-limit tier | Plan |
   | --- | --- | --- |
   | `claude_pro` | `default_claude_ai` | Pro |
   | `claude_max` | `default_claude_max_5x` | Max |
   | `claude_max` | `default_claude_max_20x` | Ultra (formerly Max 20x) |
   | `claude_team` | any | Team |
   | `claude_enterprise` | any | Enterprise |
   | any | `default_claude_zero` | Free |

3. Nothing found (an API key, a cloud provider, no login): no plan row is shown. Ask the
   user, then pass `--plan`.

The session logs don't record how much of each limit is used, so the skill reports which
limits apply, not how full they are. The Esitimaty plugin shows the live percentages.
