# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Backward-Compatibility Checks for Invoice Lookup Client

- The existing invoice client calls GET /v1/invoices/{id} and for successful lookups, it must preserve the invoiceId, status, and total fields unchanged to maintain backward compatibility.
- When an invalid invoice ID is provided, the client returns a validation response containing code and message fields, ensuring consistency in error handling.
- Compatibility testing involves running identical successful invoice lookups against both legacy and candidate APIs, then comparing the status codes and response fields for any discrepancies.
- Repeat compatibility tests using invalid invoice IDs to compare validation statuses and error response shapes, documenting any differences for further review to assure consistent error responses.
- These compatibility checks are critical as emphasized in the invoice API release readiness context to ensure smooth release and minimize potential issues.
