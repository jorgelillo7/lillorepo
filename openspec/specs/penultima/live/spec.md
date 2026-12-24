# Capability: live

A change at a table reaches every page that has it open at once, over one socket per
page. The socket only brings news: a tap is still a request, the database is still the
truth, and a page without a socket asks for news as the `table` capability says.

- **Source:** `packages/penultima/src/live.ts`, `packages/penultima/src/app.ts` (`tell`,
  `listen`, `shared`), `packages/penultima/web/sync.js` (`wire`, `merge`),
  `packages/penultima/wrangler.toml` (`LIVE_SWITCH`)
- **Verified by:** `packages/penultima/tests/live.test.ts` (Vitest; the object runs
  on a stand-in for the Durable Object's sockets) and `tests/sync.test.ts` (`merge`).
  Not covered by the tests: the socket in a browser (`wire`: the ping, taking a silent
  socket for dead, trying again later each time, asking when it opens or dies),
  hibernation, and Cloudflare's own handling of an upgrade.

---

### Requirement: A stored change is passed on to the table's open pages

When a write changes a table, the Worker SHALL hand the new state to that table's
object, which SHALL send it to every socket open there and to no other table's. A
write that changes nothing SHALL NOT be passed on. What is passed on SHALL be the
state every page may see: no browser's hash, no push address, and neither who a page
is at the table nor whether it is rung.

#### Scenario: two pages and a stranger
- **WHEN** two pages listen to a table, one to another address, and a round is called at the first table
- **THEN** each of the two hears the new state once, with its version and the open round, and the third hears nothing
- *Verifies:* `live.test.ts: a change reaches every open page of its table, and no other table's`

#### Scenario: nothing private on the socket
- **WHEN** a page listens and somebody at the table turns notifications on
- **THEN** what it hears holds no seat, no address, no hash, and neither `me` nor `bell`
- *Verifies:* `live.test.ts: what goes to every page says nothing of any browser`

#### Scenario: the same tap twice
- **WHEN** an action already applied is sent again with the same id
- **THEN** the pages hear nothing
- *Verifies:* `live.test.ts: a tap that changes nothing is not told`

### Requirement: A write never depends on the sockets

A socket that fails SHALL NOT keep the others from hearing, and an object that cannot
be reached SHALL NOT fail the write. With `LIVE_SWITCH` set to `off` the Worker SHALL
pass nothing on and SHALL answer 503 to a page that asks to listen, and writes SHALL
go on.

#### Scenario: one page gone
- **WHEN** one of two listening sockets throws on send and a round is called
- **THEN** the other hears it
- *Verifies:* `live.test.ts: a page that has gone does not keep the others from hearing`

#### Scenario: the objects are down
- **WHEN** reaching the table's object fails and a round is called
- **THEN** the round is stored and answered
- *Verifies:* `live.test.ts: with the sockets down the tap still counts`

#### Scenario: switched off
- **WHEN** the switch is off, a page asks to listen and a round is called
- **THEN** the page gets 503, the round is stored, and a socket opened before hears nothing
- *Verifies:* `live.test.ts: switched off, no page listens and a tap still counts`

### Requirement: A socket that goes deaf is noticed

A page with a socket SHALL still ask for news now and then, within a minute, with
a round open or without: the change it did not hear may be the round. It SHALL open its
socket again after a tap that arrives, unless it is already waiting to try. The Worker SHALL log a change its object did not take.

#### Scenario: how often it makes sure
- **WHEN** the socket is open, with a round open and without
- **THEN** the page asks again within a minute
- *Verifies:* `sync.test.ts: with a socket the page still makes sure within a minute, a round open or not`

### Requirement: Only this site's page listens, and only the Worker speaks

A socket SHALL be opened only by a GET that asks for the upgrade, from this site's
own origin (403 otherwise), at a table that exists and has not expired (404
otherwise). Nothing else sent to that address SHALL reach the object, so nobody but
the Worker makes the pages hear something.

#### Scenario: who may listen
- **WHEN** a page of another site asks to listen, this site's page asks at an unknown table, and a plain GET is sent to a table's socket address
- **THEN** they get 403, 404 and 404
- *Verifies:* `live.test.ts: only a page of this site listens, only to a table that exists, and not without end`

#### Scenario: a forged state
- **WHEN** somebody with the link posts a made-up state to the socket address, with and without the upgrade header
- **THEN** both get 404 and the listening pages hear nothing
- *Verifies:* `live.test.ts: nobody but the Worker makes the pages hear something`

### Requirement: A table takes only so many pages

A table's object SHALL hold at most `SOCKETS` sockets. When it is full it SHALL
close the ones whose page has not said "ping" for longer than `SILENT_MS`, and only
those; with none to let go, a new page SHALL be answered 503.

#### Scenario: a full table
- **WHEN** `SOCKETS` pages that pinged 20 seconds ago are listening and one more asks, and again when one of them has been silent for ten minutes
- **THEN** the first time nobody is closed and the answer is 503; the second time only the silent one is closed
- *Verifies:* `live.test.ts: a full table lets go of the pages that went without a word, and of nobody else`

### Requirement: Late news never replaces newer news

The page SHALL keep what everybody sees and what only this browser is told (who it
is at the table, whether it is rung) apart, each with the version that brought it.
The shared state SHALL be replaced only by a higher version. The personal part SHALL
be taken only from an answer to this browser's own request, at a version not older
than the one it has. News that changes nothing SHALL leave the page as it is.

#### Scenario: an answer that comes late
- **WHEN** the socket has brought version 5 and the answer to this browser's own request arrives with version 4 and its seat
- **THEN** the page is at version 5 and knows its seat
- *Verifies:* `sync.test.ts: an answer that comes late says who I am without taking back newer news`

#### Scenario: the socket gets there first
- **WHEN** the socket brings version 4 before the answer that turned notifications on, also version 4
- **THEN** the page is at version 4 and shows notifications as on
- *Verifies:* `sync.test.ts: the socket getting there first does not hide that my notifications are on`

#### Scenario: nothing new
- **WHEN** the same answer arrives again, then an older one, then the same version over the socket
- **THEN** what the page knows is the same object each time
- *Verifies:* `sync.test.ts: what brings nothing new changes nothing, and what is older neither`
