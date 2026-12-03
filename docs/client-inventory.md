# Invoice API client inventory

## Synthetic data for the Inbox to Task demo.

## Invoice lookup client
The existing invoice client calls GET /v1/invoices/{id}. A successful lookup returns HTTP 200 and preserves the invoiceId, status, and total fields. A malformed invoice ID returns HTTP 400 with a validation response containing code and message fields. A valid but unknown invoice ID returns HTTP 404. The candidate version preserves the same status codes and response fields as the legacy version for these cases.

## Invoice creation client
The demo write operation is POST /v1/invoices. A first successful creation returns HTTP 201. When retrying the same logical request, the client reuses the same Idempotency-Key and request body. The server returns the original successful result for a matching replay rather than creating another invoice. The full replay policy is defined in invoice-api-retry-policy.md.