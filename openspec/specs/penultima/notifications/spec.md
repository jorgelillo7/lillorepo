# Capability: notifications

A phone that asked for it is told when somebody calls a round, with the page closed or
the phone locked, and the push services learn nothing about the table.

- **Source:** `packages/penultima/src/push.ts`, `packages/penultima/src/app.ts`,
  `packages/penultima/web/bell.js`, `packages/penultima/web/sw.js`
- **Verified by:** `packages/penultima/tests/push.test.ts` (Vitest; `fetch` is
  replaced, so no push service is called). The service worker and the permission run
  in a browser and are not covered by the tests: asking the table who calls, showing
  and clearing the notification, opening the table from it, and the iPhone's need for
  the home screen. Not tried yet on a real phone.

---

### Requirement: A round rings whoever has to answer it

When a call opens a round, the Worker SHALL send a Web Push to the browsers that asked
for it and sit as a person who is still there, has not answered that round and did not
call it. It SHALL do so after answering the caller, SHALL ring an address once however
many people it answers for, and SHALL send at most `RINGS` for one round. A call that opens no round, and any other action, SHALL ring nobody.

#### Scenario: one calls, the other is rung
- **WHEN** two people asked to be told and one calls a round, then the other calls again and orders
- **THEN** only the one who did not call is rung, once
- *Verifies:* `push.test.ts: a round rings the phones that asked for it, but not the one that called it`

#### Scenario: gone, or no longer wanted
- **WHEN** one person turned the notifications off for a round, and for the next one turned them on again and left
- **THEN** neither round rings them
- *Verifies:* `push.test.ts: whoever left or no longer wants it is not rung`

#### Scenario: one phone answering for two people
- **WHEN** two browsers of the table gave the same push address and a round is called
- **THEN** that address is rung once
- *Verifies:* `push.test.ts: a phone is rung once a round, whoever it answers for`

#### Scenario: one phone, two seats
- **WHEN** two browsers that sit as different people gave the same push address and a third person calls a round
- **THEN** that address is rung once
- *Verifies:* `push.test.ts: a phone is rung once a round, whoever it answers for`

### Requirement: The message says nothing

The push SHALL carry no Topic header, which Apple refuses, and no body, so nothing about the table reaches a push service; the
phone SHALL ask the table what was called. It SHALL be signed with VAPID (RFC 8292):
an ES256 token for that push service's origin, with the site as its subject, made with
the private key in the `VAPID_KEY` secret and sent with the matching public key.
Without the secret, or with one that is not such a key, nobody SHALL be rung, the
round SHALL open all the same, and the secret's text SHALL NOT be logged.

#### Scenario: what a push service receives
- **WHEN** a round rings a phone
- **THEN** the request has no body, and its token names the push service and the site and verifies against the key pair's public half, which is sent with it
- *Verifies:* `push.test.ts: the notification is empty and signed for its push service`

#### Scenario: a push that is refused
- **WHEN** a push service refuses a push with a reason
- **THEN** the log says which service, the status and the reason, and not the address
- *Verifies:* `push.test.ts: a push refused is logged with its reason, not with the address`

#### Scenario: a secret that is not a key
- **WHEN** `VAPID_KEY` holds anything but a P-256 private key and a round is called
- **THEN** the round opens, nobody is rung and the log does not repeat the secret
- *Verifies:* `push.test.ts: a signing key that is not one rings nobody, and does not stop the round or reach the log`

#### Scenario: a secret pasted wrong
- **WHEN** `VAPID_KEY` holds something that is not a key and a round is called
- **THEN** the round is open, nobody is rung, and the log does not hold the secret
- *Verifies:* `push.test.ts: a signing key that is not one rings nobody, and does not stop the round or reach the log`

### Requirement: Only a push service is an address

A browser SHALL give its push address with the `bell` action and take it back with an
empty one. The Worker SHALL keep an address only if it is an `https` address, with no
port and no credentials, whose host is exactly `fcm.googleapis.com`,
`web.push.apple.com` or `updates.push.services.mozilla.com`, or is under
`notify.windows.com`, and at most `LONGEST` characters; anything else SHALL be refused with `address`, so the
Worker cannot be made to call another host.

#### Scenario: good and bad addresses
- **WHEN** addresses of the four push services, and others on plain http, other hosts, look-alike hosts, a port, credentials, a bare IP, nothing, a number and an overlong one are offered
- **THEN** the first four are kept and every other is refused
- *Verifies:* `push.test.ts: only the browsers' own push services are taken as an address`

### Requirement: Addresses stay private and do not outlive their phone

A read SHALL tell a browser whether it is rung and SHALL NOT carry any address. An
address the push service answers 404 or 410 for SHALL be forgotten, in one statement
and only where it is still the address kept, so one sent since is not lost. A browser
that turns the notifications off SHALL give its push address up, for every table. A
push that fails SHALL NOT fail the call that caused it.

#### Scenario: what a page sees
- **WHEN** a browser that asked to be told reads the table
- **THEN** the answer says it is rung and holds no push address
- *Verifies:* `push.test.ts: a page is told whether it is rung, never the address of anybody`

#### Scenario: a dead address, and a push service that is down
- **WHEN** a push service answers 410 for a phone, and later a push fails outright
- **THEN** that phone is no longer rung and its page is told so, and both rounds are open
- *Verifies:* `push.test.ts: an address that no longer exists is forgotten, and one that fails does not stop the round`
