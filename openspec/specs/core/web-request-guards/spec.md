# Capability: web-request-guards

The basics every public Flask app in the repo needs behind Cloud Run: CSRF
protection on form POSTs, an abuse brake on public endpoints, and correct
absolute URLs behind the proxy that terminates TLS.

- **Source:** `core/web/csrf.py`, `core/web/ratelimit.py`, `core/web/proxy.py`,
  `core/web/headers.py`
- **Verified by:** `core/tests/test_web.py`; the proxy fix through
  `packages/be_water/web/tests/test_routes.py`

---

### Requirement: Form POSTs carry a per-session CSRF token

`get_csrf_token()` SHALL return a random token stored in the signed session
cookie, created on first access and stable for the rest of the session.
`verify_csrf_token()` SHALL accept a POST only when the submitted `csrf_token`
form field matches the session's token, compared in constant time. It SHALL
reject the request when either side is missing.

A handful of admin and contribution forms do not justify Flask-WTF. The
session cookie is already signed, so it is a safe place for the token. The
constant-time comparison stops the token being guessed one character at a
time.

#### Scenario: stable token, reject missing or wrong, accept match
- **WHEN** the token is read twice in one session **THEN** it is the same
  value, at least 20 characters long
- **WHEN** the form carries no token, or one different from the session's
  **THEN** verification fails
- **WHEN** the form's token matches the session's **THEN** verification passes
- *Verifies:* `test_csrf_token_is_stable_per_session`,
  `test_verify_rejects_missing_and_wrong_token`,
  `test_verify_accepts_matching_token`

### Requirement: A sliding-window brake per key

`RateLimiter(max_events, window_seconds).allow(key)` SHALL allow at most
`max_events` attempts per key within any `window_seconds`, count keys
independently, and allow the key again once old attempts slide out of the
window. `reset()` SHALL clear every key. Past `PRUNE_ABOVE` keys, the ones
whose window has passed SHALL be dropped, so an instance does not keep every
address it ever saw.

This blunts bursts and simple bots at no cost. The state is deliberately per
Cloud Run instance, not shared: it is an abuse brake, not an accounting-grade
quota, and making it one would need a shared store the traffic does not
justify.

#### Scenario: block, independent keys, recover, reset
- **WHEN** a key exceeds `max_events` inside the window **THEN** `allow`
  returns False, while another key is still allowed
- **WHEN** the window slides past the old attempts **THEN** the key is allowed
  again
- **WHEN** `reset()` is called **THEN** a blocked key is allowed immediately
- *Verifies:* `test_rate_limiter_blocks_then_recovers`,
  `test_rate_limiter_reset`,
  `test_rate_limiter_drops_the_keys_whose_window_has_passed`

### Requirement: The limiter keys on the address Cloud Run saw

`client_ip()` SHALL return the last `X-Forwarded-For` entry — the connecting
address Cloud Run appends — and the peer address when the header is absent.
Earlier entries are whatever the client sent; keying on them let a fresh
spoofed value per request skip every limit. This assumes Cloud Run is the only
proxy in front; a load balancer would append its own address after the
client's.

#### Scenario: a spoofed prefix is ignored
- **WHEN** the header is `6.6.6.6, 203.0.113.9` **THEN** the key is
  `203.0.113.9`
- **WHEN** there is no header **THEN** the key is the peer address
- *Verifies:* `test_client_ip_is_the_address_cloud_run_appended`,
  `test_client_ip_without_the_header_is_the_peer`

### Requirement: Absolute URLs follow the forwarded scheme

`trust_proxy(app)` SHALL make the app honour `X-Forwarded-Proto` and
`X-Forwarded-Host` from exactly one upstream proxy. It SHALL NOT rewrite the
client address.

Cloud Run terminates TLS and forwards the original scheme, which Flask ignores
by default. Without this, every absolute URL comes out as `http://`: a sitemap
advertised 82 URLs that each answered with a redirect, and Google Sign-In
refuses an http redirect URI. Cloud Run is always the single proxy in front of
these services. The client IP is left alone because the rate limiters read
`X-Forwarded-For` themselves.

#### Scenario: https behind the proxy
- **WHEN** a request arrives with `X-Forwarded-Proto: https` **THEN** absolute
  URLs the app builds use `https://`
- *Verifies:* `test_absolute_urls_follow_the_forwarded_scheme`

### Requirement: A nonce-based Content-Security-Policy when a web asks for one

`add_security_headers(app, csp=policy)` SHALL send a `Content-Security-Policy`
built from `policy`, with `'nonce-{nonce}'` replaced by a fresh random nonce
per request — the same value templates read through `csp_nonce()` — and a
`report-uri /csp-report`. `/csp-report` SHALL log what the browser blocked as a
WARNING and answer 204. Without `csp`, no policy header is sent.

#### Scenario: nonce, rotation, reporting, opt-in
- **WHEN** a page is served **THEN** its header's nonce is the one the page's
  `<script>` carries, and the header ends in `report-uri /csp-report`
- **WHEN** two requests are served **THEN** their nonces differ
- **WHEN** the browser posts a violation **THEN** it is logged as a WARNING
  naming the blocked URI, and the answer is 204
- **WHEN** no policy is given **THEN** no `Content-Security-Policy` is sent
- *Verifies:* `test_csp_nonce_in_header_matches_the_page`,
  `test_csp_nonce_changes_every_request`, `test_csp_report_is_logged_as_a_warning`,
  `test_no_csp_unless_asked`

### Requirement: Static files are cached for good under a versioned URL

`version_static_urls` SHALL add `?v=<first 12 hex of the file's SHA-256>` to every
`url_for('static', …)` of a file that exists, and SHALL serve a static request whose `v`
matches the file with `Cache-Control: public, max-age=31536000, immutable`. A request
without `v`, or with one that no longer matches, SHALL keep Flask's revalidation, so a
changed file is never served stale. Biwenger and be_water both use it.

#### Scenario: versioned URL
- **WHEN** a template asks for a static file that exists, and for one that does not
- **THEN** the first URL carries `v`, the second does not
- *Verifies:* `core/tests/test_web.py: test_static_urls_carry_a_hash_of_the_file`

#### Scenario: cached for good only when the version matches
- **WHEN** the versioned URL, the bare path and a stale version are requested
- **THEN** only the versioned URL is immutable
- *Verifies:* `core/tests/test_web.py: test_a_versioned_static_request_is_cached_for_good`

### Requirement: Rendered text is gzipped

`compress_responses` SHALL gzip a response whose type is HTML, CSS, plain text, JSON,
JavaScript, a web manifest or SVG, when the client's `Accept-Encoding` names gzip and the
body is at least 1 KiB, adding `Vary: Accept-Encoding` and weakening a strong ETag. It
SHALL leave alone file passthroughs, streams, bodies under 1 KiB, other types and
clients without gzip. Biwenger, be_water and chucknorris_bot use it.

#### Scenario: compressed
- **WHEN** a client accepting gzip asks for a page or JSON over 1 KiB
- **THEN** it gets `Content-Encoding: gzip` that decompresses to the plain body
- *Verifies:* `core/tests/test_web.py: test_text_over_1kib_is_gzipped_when_accepted`,
  `test_web_app.py: test_pages_are_gzipped_for_a_client_that_accepts_it`

#### Scenario: left alone
- **WHEN** the client does not accept gzip, the body is small, or it is an image
- **THEN** no `Content-Encoding` is set
- *Verifies:* `core/tests/test_web.py: test_small_bodies_images_and_clients_without_gzip_are_left_alone`

### Requirement: Device APIs off, window isolated, session cookie host-bound

`add_security_headers` SHALL also send a `Permissions-Policy` turning off camera,
microphone, geolocation, payment, USB, serial, Bluetooth and topics, and
`Cross-Origin-Opener-Policy: same-origin-allow-popups` (Google Sign-In's popup must
work). `harden_session_cookie` SHALL name a Secure session cookie `__Host-session`, with
`Path=/` and no domain, and leave Flask's name when the cookie is not Secure (local HTTP).

#### Scenario: headers
- **WHEN** any response is sent
- **THEN** it carries both headers
- *Verifies:* `core/tests/test_web.py: test_every_response_carries_permissions_policy_and_coop`

#### Scenario: cookie name
- **WHEN** the session cookie is Secure, and when it is not
- **THEN** it is `__Host-session` with `Path=/`, and `session` respectively
- *Verifies:* `core/tests/test_web.py: test_a_secure_session_cookie_takes_the_host_prefix_and_plain_http_does_not`,
  `test_web_app.py: test_the_session_cookie_carries_the_host_prefix`
