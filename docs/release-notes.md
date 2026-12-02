# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Backward-compatibility and rollback readiness for invoice lookup client

- Successful invoice lookups verify preservation of invoiceId, status, and total fields consistent with existing client specifications.
- Invalid invoice ID requests return validation error responses including code and message fields, matching current client behavior.
- Compatibility tests compare legacy and candidate APIs for valid and invalid invoice lookups by examining status codes and response fields to identify discrepancies.
- Release notes include results from compatibility checks for both successful and failed invoice lookups, ensuring transparency of maintained behavior.
- Rollback procedures are prepared to restore previous routing and verify endpoint stability if critical issues arise during or after cutover.
- Rollback triggers based on 5xx error rates and ownership by the on-call release lead are noted in release documentation for quick decision-making.
