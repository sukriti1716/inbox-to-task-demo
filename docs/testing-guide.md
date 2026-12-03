# Invoice API testing guide
## Synthetic test procedures for the Inbox to Task demo.

## Backward compatibility checks for invoice lookup
Run the same successful invoice lookup against the legacy and candidate APIs. Compare the HTTP 200 status code and verify that both responses preserve invoiceId, status, and total. Repeat with a malformed invoice ID. Compare HTTP 400 and verify that both responses contain code and message. Use a valid but unknown invoice ID to confirm both return HTTP 404. Record any differences for review.

## Retry verification for transient recovery and exhausted attempts
Use a stub or test proxy to return HTTP 503 on the first invoice lookup attempt and HTTP 200 on the next. Verify that the client returns the successful response and the trace records two attempts. Next, return HTTP 503 on every attempt. With INVOICE_API_MAX_ATTEMPTS=3, verify that the trace records three total attempts and that the client surfaces the final failure without sending a fourth request. Repeat with HTTP 400 and verify that the client stops after the first attempt.

## Duplicate-prevention verification for invoice writes
In staging, submit a POST /v1/invoices request with an Idempotency-Key. Allow the service to store the record, but simulate a dropped response before the client receives it. Retry the identical request with the same key within 24 hours. Verify that the retry returns the original HTTP 201 result and invoiceId and that storage contains only one matching record. Repeat with the same key and a changed payload. Verify HTTP 409 and confirm that no additional invoice was created.
#
# Test evidence
For each executed test, record the environment, build version, scenario, observed HTTP status, attempt count, invoiceId or matching record count when relevant, and a trace or run link. Keep source documentation and observed evidence distinct. A proposed checklist does not establish that tests passed.