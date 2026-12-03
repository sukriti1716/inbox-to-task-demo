# Invoice API release policy

Synthetic release rules for the Inbox to Task demo.

## Release gates and ownership
The release owner coordinates the deployment review. Before cutover, obtain recorded results for invoice lookup compatibility, retry behavior, and duplicate prevention. Confirm the monitoring dashboard, pre-cutover error baseline, and previous routing configuration. The release owner communicates the confirmed deployment window and reporting channel to support.

## Rollback trigger and decision owner
Start rollback if the migrated invoice API's 5xx rate exceeds 2% for five consecutive minutes after cutover. The on-call release lead owns the rollback decision and coordinates recovery. Use rollback-runbook.md to restore previous routing and verify that service health returns to the baseline.

## Recording release decisions
The release owner records the deployed version, decision time, and links to test evidence. For a rollback, record when the trigger was met, who made the decision, when old routing was restored, and the outcome of post-rollback verification.