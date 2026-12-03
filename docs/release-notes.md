# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Backward-Compatibility Checks for Invoice Lookup Client

- Successful invoice lookups must preserve key fields: invoiceId, status, and total to ensure compatibility with the existing client.
- Invalid invoice IDs should return a validation response containing code and message fields, matching the current API behavior.
- Run the same successful invoice lookup against both the legacy and candidate APIs, comparing status codes and response fields carefully.
- Repeat the API call using an invalid invoice ID and compare validation status and error response shapes between legacy and candidate APIs, noting any differences for review.
- These compatibility checks must be considered preparatory steps and should not be assumed to have been performed prior to this release.
