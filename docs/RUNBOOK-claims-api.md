# Runbook: claims-api SLO alerts

Every alert links here. If an alert has no runbook, it shouldn't page.

## ClaimsApiSubmitAvailabilityFastBurn / ClaimsApiSubmitLatencyFastBurn (page)

Members can't submit claims, or submissions are slow, fast enough to spend
the month's error budget in about two to five days.

1. **Confirm impact.** Open the Grafana dashboard *SLOs: claims-api*. Check
   the 5-minute SLI and the burn-rate panel. Is it still burning?
2. **Look for a recent change.** Deploys, config changes, feature flags in
   the last hour. If one lines up, roll it back first and investigate after.
3. **Check dependencies.** The claims store, the network path, upstream auth.
   In this demo, `curl localhost:8000/admin/chaos` shows injected faults.
4. **Mitigate.** Roll back, fail over, or shed load. Restoring service comes
   before finding the root cause.
5. **Record.** The incident bridge keeps one incident per service and SLO;
   add what you did to its notes. Open a postmortem if more than 10% of the
   budget was spent.

## ClaimsApiSubmitAvailabilitySlowBurn / ClaimsApiSubmitLatencySlowBurn (ticket)

A small, steady failure rate that would spend the budget before the end of
the window. Not urgent tonight; fix it this week.

1. Find which errors or slow requests make up the burn (status codes, routes).
2. Create a backlog item with the error rate and the budget remaining.
3. If the budget is already below 25%, raise it at the weekly SLO review.
