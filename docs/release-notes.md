# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Backward-Compatibility Checks for Invoice Lookup Client

- The invoice lookup client uses GET /v1/invoices/{id} to retrieve invoice data, requiring preservation of key fields like invoiceId, status, and total upon successful lookup.
- For invalid invoice IDs, the client expects a validation response including code and message fields to handle errors consistently.
- Backward-compatibility checks consist of comparing responses from the legacy and candidate APIs for both successful lookups and invalid ID cases, verifying matching status codes and response structures.
- Any differences in validation status or error response shape between the legacy and candidate APIs must be recorded and reviewed to ensure compatibility.
