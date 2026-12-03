
# Invoice API retry policy

## Synthetic demo configuration. These values describe the demo service only.

## Configured maximum attempts and retry conditions
The invoice client's demo retry policy allows a maximum of three total HTTP attempts per logical request, including the initial attempt. That means at most two retries. The demo environment sets INVOICE_API_MAX_ATTEMPTS=3 in the invoice client configuration. The client retries connection timeouts and HTTP 502, 503, or 504 responses. It does not retry HTTP 400, 404, or 409 validation or request-conflict responses. GET /v1/invoices/{id} can use this policy. Automatic retries of POST /v1/invoices require an Idempotency-Key.

## Duplicate prevention for invoice creation
For POST /v1/invoices, the client creates one Idempotency-Key per logical request and reuses that key and identical payload on every retry. The service stores the request fingerprint and successful response under the key, with a 24-hour retention period in the demo. Replaying the same key and payload within that window returns the original HTTP 201 result and invoiceId without creating a second record. Reusing the same key with a different payload returns HTTP 409. The client sends a POST without a key only once because automatic replay may create a duplicate.

## Release-note facts and evidence
The documented retry limit is three total attempts, inclusive of the original request. Duplicate prevention for eligible invoice writes depends on reusing the same key and payload within the 24-hour window. Use testing-guide.md for the temporary failure, limit exhaustion, lost response, and conflicting payload scenarios. Record observed outcomes only after executing those checks.





