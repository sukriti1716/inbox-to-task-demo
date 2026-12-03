# Invoice API release notes

## Release scope

Prepare the invoice API for the upcoming release.

## Retry-Readiness Summary

- The Invoice API client allows up to three total HTTP attempts per logical request, including one initial attempt and up to two retries. Retries are triggered on connection timeouts and HTTP 502, 503, or 504 errors, but not on HTTP 400, 404, or 409 responses. POST requests require an Idempotency-Key for retries to avoid duplicate invoice creation.
- QA should verify retry logic by simulating transient failures such as HTTP 503 followed by a successful 200 response to confirm the client retries exactly once before succeeding. They should also simulate continuous HTTP 503 errors to ensure the client retries twice then surfaces failure after three total attempts. Testing termination on HTTP 400 errors is required to confirm no retries occur.
- The Invoice API team owns retry behavior and readiness, responsible for monitoring retry-related metrics and alerts. Operational readiness includes monitoring 5xx rate, latency, retries per request, and duplicate record indicators, escalating issues to the release lead or service owner as appropriate.
