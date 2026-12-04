// Claude subscription plans and the usage limits each one has. Pure functions, no `$`.
//
// Sources: https://claude.com/pricing and the support article "Use Claude Code with
// your Pro, Max, or Ultra plan" (checked 2026-12-04):
// - Pro: a 5-hour session limit and a weekly limit, the 1x baseline.
// - Max: 5x Pro every 5 hours and every week, plus a separate weekly Fable limit.
// - Ultra (the former Max 20x): 10x Pro every week, plus a separate weekly Fable
//   limit; verified Ultra accounts have NO 5-hour limit (an unverified one may have
//   a temporary one).
// - Team: per seat; a standard seat is "more usage than Pro", a premium seat 5x a
//   standard one. No fixed figures published.
// - Enterprise: seat price plus usage at API rates; admins set spend limits.
// - API key / cloud provider: billed per token, no plan limits.

import type { PlanId } from '../types'

export type { PlanId }

/** Whether a plan has a window: yes, no, or unknown (shown only once Claude Code reports it). */
export type Has = true | false | 'maybe'

export type Plan = {
  id: PlanId
  /** As people say it. */
  name: string
  /** The plan's allowance in a few words, for the line under its name. */
  summary: string
  /** The 5-hour session window. */
  fiveHour: Has
  /** The weekly window. */
  weekly: Has
  /** A separate weekly limit for Fable models. */
  fableWeekly: boolean
}

export const PLANS: Record<PlanId, Plan> = {
  free: { id: 'free', name: 'Free', summary: 'limited usage every 5 hours and every week', fiveHour: true, weekly: true, fableWeekly: false },
  pro: { id: 'pro', name: 'Pro', summary: '5-hour and weekly limits (1× baseline)', fiveHour: true, weekly: true, fableWeekly: false },
  max: { id: 'max', name: 'Max', summary: '5× Pro every 5 hours and every week', fiveHour: true, weekly: true, fableWeekly: true },
  ultra: { id: 'ultra', name: 'Ultra', summary: '10× Pro every week · no 5-hour limit', fiveHour: false, weekly: true, fableWeekly: true },
  team: { id: 'team', name: 'Team', summary: 'per-seat limits set by the seat type', fiveHour: 'maybe', weekly: 'maybe', fableWeekly: false },
  enterprise: { id: 'enterprise', name: 'Enterprise', summary: 'usage at API rates · admin spend limits', fiveHour: 'maybe', weekly: 'maybe', fableWeekly: false },
  api: { id: 'api', name: 'API', summary: 'billed per token · no plan limits', fiveHour: false, weekly: false, fableWeekly: false },
  custom: { id: 'custom', name: 'Custom', summary: 'limits as Claude Code reports them', fiveHour: 'maybe', weekly: 'maybe', fableWeekly: false },
  unknown: { id: 'unknown', name: 'Unknown', summary: 'limits as Claude Code reports them', fiveHour: 'maybe', weekly: 'maybe', fableWeekly: false },
}

/** The names `/progress plan <name>` takes, besides `auto`. */
export const PLAN_CHOICES: readonly PlanId[] = ['free', 'pro', 'max', 'ultra', 'team', 'enterprise', 'api', 'custom']

/** What Claude Code records about the signed-in account (the `oauthAccount` of its global config). */
export type Account = {
  organizationType?: string | null
  organizationRateLimitTier?: string | null
  userRateLimitTier?: string | null
  seatTier?: string | null
}

/**
 * The plan of a claude.ai login, from the account record. The rate-limit tier
 * tells Max from Ultra: both are `claude_max`, Ultra on the `max_20x` tier.
 */
export function planOfAccount(a: Account | undefined): PlanId {
  if (!a) return 'unknown'
  const type = (a.organizationType ?? '').toLowerCase()
  const tier = `${a.userRateLimitTier ?? ''} ${a.organizationRateLimitTier ?? ''}`.toLowerCase()
  if (type.includes('enterprise')) return 'enterprise'
  if (type.includes('team')) return 'team'
  if (type.includes('ultra') || tier.includes('max_20x') || tier.includes('ultra')) return 'ultra'
  if (type.includes('max') || tier.includes('max_5x') || tier.includes('max')) return 'max'
  if (type.includes('pro') || /\bdefault_claude_ai\b/.test(tier)) return 'pro'
  if (type.includes('free') || tier.includes('zero')) return 'free'
  return 'unknown'
}

/** The plan from the welcome banner's label (`Claude Max`, `Claude API`, ...): it can't tell Ultra from Max. */
export function planOfLabel(label: string | undefined): PlanId {
  const s = (label ?? '').toLowerCase()
  if (s.includes('ultra')) return 'ultra'
  if (s.includes('max')) return 'max'
  if (s.includes('pro')) return 'pro'
  if (s.includes('team')) return 'team'
  if (s.includes('enterprise')) return 'enterprise'
  if (s.includes('free')) return 'free'
  if (s.includes('api')) return 'api'
  return 'unknown'
}

/** How the session signs in (`$.session.identity().kind`): only a claude.ai login has a plan. */
export function isPlanLogin(kind: string): boolean {
  return kind === 'claude.ai' || kind === 'oauth-token'
}

export type LimitRow =
  /** A window Claude Code reported: draw its gauge. `isTemporary`: the plan has none, so it's a temporary one. */
  | { kind: string; state: 'reading'; percentUsed: number; resetsAt?: string; isTemporary: boolean }
  /** A window the plan has but no reading yet. */
  | { kind: string; state: 'waiting' }
  /** A window the plan doesn't have. */
  | { kind: string; state: 'none' }

const ORDER = ['five_hour', 'seven_day']

/**
 * The limit rows to show for a plan: each window Claude Code reported, plus the
 * plan's own windows not yet read, plus a "none" row for a window the plan lacks
 * (Ultra's 5-hour). A window the plan lacks but Claude Code still reports is kept,
 * marked temporary: the numbers always win over the table.
 */
export function limitRows(
  plan: Plan,
  reported: readonly { kind: string; percentUsed: number; resetsAt?: string }[],
): LimitRow[] {
  const rows: LimitRow[] = []
  const has: Record<string, Has> = { five_hour: plan.fiveHour, seven_day: plan.weekly }
  for (const kind of ORDER) {
    const r = reported.find(l => l.kind === kind)
    if (r) rows.push({ kind, state: 'reading', percentUsed: r.percentUsed, resetsAt: r.resetsAt, isTemporary: has[kind] === false })
    else if (has[kind] === true) rows.push({ kind, state: 'waiting' })
    else if (has[kind] === false && plan.id !== 'api') rows.push({ kind, state: 'none' })
  }
  for (const r of reported) {
    if (ORDER.includes(r.kind)) continue
    rows.push({ kind: r.kind, state: 'reading', percentUsed: r.percentUsed, resetsAt: r.resetsAt, isTemporary: false })
  }
  return rows
}
