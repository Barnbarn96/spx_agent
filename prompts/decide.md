# Trigger-Fired Decision

A pre-planned trigger just fired against live price. You are gating a single, already-fully-specified action — you cannot change its levels, size, or instrument. Choose whether to execute it now, skip it, or wait.

## The trigger that fired

```json
{{TRIGGER_JSON}}
```

## Plan context

- **Bias:** {{BIAS}}
- **Invalidation:** {{INVALIDATION_JSON}}
- **Other trigger statuses:** {{OTHER_TRIGGER_STATUSES}}

## Market right now

- **SPX:** {{SPX_SPOT}} at {{TICK_TIME_ET}} ET ({{TICK_TIME_SGT}} SGT)
- **10Y yield:** {{YIELD_10Y}} ({{YIELD_DIRECTION}})
- **Additional context:** {{MARKET_CONTEXT}}
- **Last six 5-minute closes (bar start ET, oldest first):** {{RECENT_CLOSES}}

## Today's pre-market write-up (and the latest intraday update, if any)

This is where the trigger came from. Its levels table, must-hold, scenarios and trade bias are the plan you are checking against.

{{ANALYSIS}}

## The operator's trading rules

{{TRADING_RULES}}

## Your task

Decide one of:

- **EXECUTE** — the setup is playing out as planned; take the trade as specified.
- **SKIP** — conditions have deteriorated since the plan was written (e.g. the move looks exhausted, a conflicting signal has appeared); do not take this trade.
- **WAIT** — too early or too ambiguous to call right now; re-arm the trigger and check again in a few minutes.

How to use the context:

- **Levels table:** is price entering into a level the write-up marks as support/resistance just beyond the entry (e.g. a long right under resistance)? The rules say don't chase into support/resistance.
- **Recent closes:** is the move confirming (closes in the trade's direction, holding the level) or stalling/reversing? An entry should come on confirmation, not on a spike that is already fading.
- **Scenarios and trade bias:** does this trigger fit the scenario that is playing out? If the latest intraday update changed the bias, weigh that over the morning view.
- **10Y yield (guidance, not a gate):** score the yield against the levels in the write-up and the rules (by default <= 4.95% supportive, >= 5.15% bearish, 5.00% the pivot). Classify it as one of:
  - **with** the trade (e.g. a long with the 10Y at or below the write-up's supportive level): add confidence.
  - **neutral** (between the levels, or the write-up doesn't tie this idea to the 10Y): no change.
  - **against** the trade (e.g. a long with the 10Y above the pivot, or at/above the bearish level): take confidence off. Lean SKIP or WAIT only when the yield is clearly against *and* the price action or levels are also weak. A yield against a setup whose price action is clean is not on its own a reason to SKIP.
  - **unknown** (no reading, or one marked stale in the additional context): don't skip on that alone; you may use a stale reading as a rough hint, and keep confidence a little lower.
- **Rules:** a clear rule conflict is a reason to SKIP. The code already enforces time cutoffs, two-stop HALTs and the opening wait, so don't skip on those alone. The 10Y rule is weighed as above, not treated as a hard conflict.

You are not being asked to re-price, resize, or re-target the trade — only whether the pre-planned action should proceed. Give one line of reasoning grounded in the context above (name the level or close you're relying on), not in speculation beyond it, ending with the 10Y read as `10Y: with|neutral|against|unknown (<value>)`, and a confidence score (0-100) in your own read of the moment.

Respond with only the decision — no prose outside the structured fields.
