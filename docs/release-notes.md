# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Backward-compatibility checks for invoice lookup client

- Successful invoice lookups on both legacy and candidate APIs return HTTP 200 and preserve the invoiceId, status, and total fields, maintaining legacy response structure.
- Malformed invoice IDs yield HTTP 400 with a validation response that includes code and message fields, consistent across both API versions.
- Valid but unknown invoice IDs result in HTTP 404 responses on both the legacy and candidate APIs, confirming aligned error handling.
- Backwards compatibility tests involve running identical requests against both API versions for the above cases and recording any differences for subsequent review.
