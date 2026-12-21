# SLOs in one page

How to explain SLOs to a team that has never used them, using this repo as
the example. Read it aloud; it takes about four minutes.

## The three words

**SLI (service level indicator)** is a measurement of what users experience,
always written as a ratio:

```SLI = good events / valid events
```

**SLO (service level objective)** is the target for that ratio over a window:
"99.5% of claim submissions succeed, measured over 28 days."

**Error budget** is what the SLO allows to go wrong: 100% minus the SLO. At
99.5%, half a percent of submissions may fail. Over 28 days that is about
3.4 hours of complete outage, or a much longer stretch of partial failure.

The budget is the point. With budget left, the team ships features and takes
risks. When it's burning fast, the team stops and fixes reliability. It turns
"is the system healthy?" from an argument into a number.

## A worked example: a member submits a claim

This repo's spec is [`slos/claims-api.slo.yaml`](../slos/claims-api.slo.yaml).

1. **Start from the user journey, not a server.** The member cares that the
   claim went through and they got a confirmation. CPU and memory are causes;
   they are not the SLI.
2. **Availability SLI.** Good events are submissions the server handled
   without a 5xx error. Valid events are all submissions *except* client
   errors: a malformed claim (422) is the member's mistake, not an outage.
   Count it as valid and a flood of bad input dilutes real failures; the
   alert tests show a 10% outage looking like 1.7%.
3. **Latency SLI.** Good events are submissions that finished in under
   2 seconds. The threshold has to match a histogram bucket in the service,
   or the number is an estimate.
4. **Pick the objective from data.** If the service already runs at 99.6%,
   start at 99.5%. A target the team already misses gets ignored; 99.99% on
   day one is the most common way SLO programs die.

## How the alerts work (burn rate)

Burn rate is how fast the budget is being spent. A burn rate of 1 uses the
whole budget exactly by the end of the 28 days. A burn rate of 13.44 uses 2%
of it in one hour; left alone, the budget is gone in about two days.

| Alert | Fires when | Burn rate | Why |
|---|---|---|---|
| Page | 2% of the budget burns in 1 hour (and is still burning in the last 5 min) | 13.44x | Real, fast outage. Wake someone up. |
| Page | 5% burns in 6 hours (and in the last 30 min) | 5.6x | Serious but slower. Still urgent. |
| Ticket | 10% burns in 3 days (and in the last 6 hours) | 0.93x | Slow leak. Fix it this week. |

Each alert pairs a **long window** (is this big enough to matter?) with a
**short window** (is it still happening?). That is why a 2-minute blip does
not page, and why the page clears soon after recovery. The test file
[`tests/promtool/claims-api.test.yml`](../tests/promtool/claims-api.test.yml)
proves each of these cases against Prometheus itself.

## Rolling it out to teams that don't use SLOs yet

- Start with two or three journeys that users would call about. Not every
  endpoint.
- Use metrics the service already emits. No new instrumentation project.
- Set a target the service already meets, then tighten it later.
- Review it every week with the team leads, on one dashboard, so the numbers
  become a habit. (At Twilio this was a weekly review with 20+ engineering
  leads.)
- Agree in advance what happens when the budget runs out: for example,
  reliability work goes to the top of the next sprint. Without that policy an
  SLO is just a chart.
- Keep the spec in git next to the service, reviewed like code, with rules
  generated from it. Nobody hand-edits alert thresholds.

## Mistakes to call out

- Measuring servers instead of users.
- Starting at 100% or 99.99%. 100% means every single failure is an incident.
- Too many SLOs, so nobody looks at any of them.
- SLOs that no decision depends on.
- Counting user errors as failures, or as valid traffic.
