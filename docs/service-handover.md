# Invoice API on-call handover

## Synthetic handover guide for the Inbox to Task demo.

## Handover checklist
Give the incoming owner the service dashboard links, current alert rules, escalation contacts, and rollback runbook. Schedule a walkthrough covering how to run invoice lookup smoke tests and how to view retry attempts in a request trace. Confirm that the incoming owner can access the dashboards and locate the previous routing configuration.

## Dashboards and common alerts
Review the invoice API 5xx rate, request latency, retries per logical request, and duplicate-record indicators. Escalate a sustained increase in 5xx errors to the on-call release lead. Escalate a suspected duplicate invoice to the invoice service owner. Use the support reporting channel confirmed for the release.

## Acceptance
The incoming owner confirms dashboard access, demonstrates a smoke test, and identifies the escalation route and rollback owner. Record the handover date and any unresolved access or documentation gaps.