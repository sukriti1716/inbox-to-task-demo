# Invoice API migration checklist

## Synthetic release checklist for the Inbox to Task demo.

## Before cutover
- Verify the existing invoice lookup contract against both deployments.
- Run transient recovery, retry-limit exhaustion, and duplicate-prevention checks.
- Record the previous routing configuration and the pre-cutover 5xx baseline.
- Confirm the on-call release lead and verify access to the rollback runbook.
  
## Release communication
Before cutover, the release owner tells support the confirmed deployment window, affected service, customer-facing impact, and where to report issues. Include the escalation contact and explain how support will receive a completion or rollback update. Confirm the actual window and reporting channel with the release owner.

## After cutover
Check invoice lookup smoke tests and monitor the candidate deployment's 5xx rate. Follow release-policy.md if the rollback threshold is reached. Record the rollout outcome and share it with support.