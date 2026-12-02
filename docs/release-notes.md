# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Invoice Lookup Client Backward-Compatibility Checks

- Run successful invoice lookups using GET /v1/invoices/{id} on both legacy and candidate APIs.
- Compare the status code and verify the invoiceId, status, and total fields in the responses to ensure they match client expectations.
- Run lookups with invalid invoice IDs on both legacy and candidate APIs.
- Compare validation response status codes and verify presence of code and message fields for consistency with client requirements.
- Document and highlight any differences found during comparison to inform the team on backward compatibility status for the release notes.
