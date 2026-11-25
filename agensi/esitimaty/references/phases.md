# Phase rules

Each tool call Claude makes is sorted into a phase. Time goes to the phase under way
until the next phase starts, within each turn. Tool calls that fit no phase leave the
current phase running. Thinking before the first tool call of a turn counts toward
**Claude working**, but toward no phase.

| Phase | What counts |
| --- | --- |
| **Research** | Read, Grep, Glob, WebSearch, WebFetch, ToolSearch, Skill, Explore and guide subagents, read-only MCP tools (`search`, `list`, `get`, `read`, `fetch`, `query`…). Shell commands that only look: `ls`, `cat`, `grep`, `find`, `git status/log/diff`, `sed -n`, `strings`, `objdump`, `curl`… |
| **Plan** | EnterPlanMode, ExitPlanMode, TodoWrite, AskUserQuestion, Plan subagent |
| **Build** | Edit, Write, MultiEdit, NotebookEdit, MCP tools that change things (`create`, `update`, `write`, `generate`…), and any shell command that isn't read-only, a test or a ship command |
| **Test** | Shell commands with `test`, `pytest`, `jest`, `vitest`, `lint`, `eslint`, `ruff`, `mypy`, `tsc`, `build`, `make`, `cargo`/`gradle`/`mvn` builds, `validate`, `check`, `coverage`… |
| **Ship** | `git commit/push/merge`, `gh pr create/merge`, `gh release create`, `npm/cargo publish`, `twine upload`, `docker push`, `kubectl apply`, `terraform apply`, `vercel`, `butler push`, `deploy`, MCP tools named deploy, publish or release, Artifact |

A shell command chained with `&&`, `;` or `|` counts as Research only if every part is
read-only. Otherwise ship rules win over test, and test over build.

Phases are a good guide, not an exact record: a single command that both builds and
tests counts as one or the other.
