# Invoice API rollback runbook

## Synthetic runbook for the Inbox to Task demo.

## When to initiate rollback
Start rollback if the migrated invoice API's 5xx rate exceeds 2% for five consecutive minutes after cutover. The on-call release lead initiates and coordinates rollback. Before changing routing, record the incident start time, current target, and observed error rate.

## Restore previous routing
Pause the rollout and restore the saved pre-cutover routing configuration for the invoice API. Confirm that invoice traffic is directed to the previous stable deployment. Notify the support contact once traffic restoration is confirmed and record the restoration time.

## Verify after restoration
Run invoice lookup smoke tests against the restored endpoint. Check that a known invoice returns HTTP 200 with invoiceId, status, and total, and that a malformed ID returns HTTP 400 with code and message. Verify that the 5xx rate returns to its pre-cutover baseline. Escalate to the on-call release lead if any smoke test fails or the error rate remains elevated.