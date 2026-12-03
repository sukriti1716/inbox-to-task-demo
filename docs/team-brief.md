# Invoice API team brief

## Synthetic data for the Inbox to Task demo.

## Service and responsibilities
The Invoice API team owns client compatibility, retry behavior, release readiness, and operational handover for the invoice service. The current demo release moves traffic from a legacy deployment to a candidate deployment while preserving the existing client-facing contract.

## Where to find authoritative details
Use client-inventory.md for the existing client contract, invoice-api-retry-policy.md for configured retry and duplicate-prevention behavior, and testing-guide.md for verification steps. Use release-policy.md for cutover ownership and rollback criteria, rollback-runbook.md for restoration, migration-checklist.md for release gates, and service-handover.md for support and on-call responsibilities.

## Release-note expectations
Record expected behavior, checks to run, or observed results according to the request. Test procedures belong in a checklist. Record actual outcomes only when an execution record exists. The release owner confirms any deployment window or support channel before publishing it.