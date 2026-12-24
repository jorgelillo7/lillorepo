# Capability: live

A change at a table reaches every page that has it open at once, over one socket per
page. The socket only brings news: a tap is still a request, the database is still the
truth, and a page without a socket asks for news as the `table` capability says.

- **Source:** `packages/penultima/src/live.ts`, `packages/penultima/src/app.ts` (`tell`,
  `listen`, `shared`), `packages/penultima/web/sync.js` (`wire`, `merge`),
  `packages/penultima/wrangler.toml` (`LIVE_SWITCH`)
- **Verified by:** `packages/penultima/tests/live.test.ts` (Vitest; the object runs
  on a stand-in for the Durable Object's sockets) and `tests/sync.test.ts` (`merge`).
  `tests/follow.test.ts` follows a table with a stand-in for the browser's sockets.
  Not covered by the tests: taking a silent socket for dead and trying again later each
  time (`wire`), whether the runtime keeps the answer to the pings through a deploy,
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

A ping SHALL be answered with the highest version of the table its object has been told,
by a change passed on or by a page that comes to listen, or with a bare `pong` when it has
been told none. The answer SHALL NOT wake the object, and an object that wakes SHALL keep it.
A page that hears a version above its own SHALL ask for the table once for that version, and
again only if the question was lost; a bare `pong` SHALL make it ask when its socket has just
opened. It SHALL also ask within five minutes, with a round open or without, for a change that
never got to the object. It SHALL open its socket again after a tap that arrives, unless it is
already waiting to try. The Worker SHALL log a change its object did not take.

#### Scenario: what a ping is answered
- **WHEN** a round is called, and an older change reaches the object after it
- **THEN** a ping is answered with the round's version both times
- *Verifies:* `live.test.ts: a ping is answered with the table's version, which an object that wakes keeps and an older change does not lower`, `live.test.ts: a table that has told nothing yet answers a bare pong`

#### Scenario: a change the object never got
- **WHEN** a change cannot be handed to the object and then another page comes to listen
- **THEN** a ping is answered with that change's version
- *Verifies:* `live.test.ts: a page that comes to listen brings the version of a change its object never got`

#### Scenario: a page that is behind
- **WHEN** a page at version 1 hears version 2 in the answer to a ping, five times more once it has it, and in another page the question is lost
- **THEN** the first asks once; the other asks again at the next answer
- *Verifies:* `follow.test.ts: a version this page has not heard is asked for once, and nothing is asked while it is up to date`, `follow.test.ts: a question that is lost is asked again at the next answer to a ping, not before`

#### Scenario: no question without need
- **WHEN** the answer does not bring the version, the day's requests are spent, or the object says a bare `pong` again and again
- **THEN** the page asks once, and not at every ping
- *Verifies:* `follow.test.ts: a version that the answer does not bring is not asked for again and again`, `follow.test.ts: with the day's requests spent the answers to a ping ask for nothing`, `follow.test.ts: an object that says no version makes the page ask when the socket opens, and only then`

#### Scenario: how often it makes sure
- **WHEN** the socket is open, with a round open and without
- **THEN** the page asks again within five minutes
- *Verifies:* `sync.test.ts: with a socket the page still makes sure within five minutes, a round open or not`, `follow.test.ts: a page on screen that is told nothing asks every five minutes`

### Requirement: Coming to a table costs two requests

A page that comes to the screen SHALL ask for the table once and open one socket, on its
first load too. A hidden page SHALL ask for nothing, also when its phone is rung.

#### Scenario: arriving
- **WHEN** a page loads at a table and its first ping is answered with the version it has
- **THEN** it has asked once and opened one socket
- *Verifies:* `follow.test.ts: coming to a table asks once and opens one socket: the first answer to a ping settles the rest`

#### Scenario: a socket that dies
- **WHEN** the socket dies and the next one opens and is answered with the version the page has
- **THEN** the page has asked once more, and not again until its check
- *Verifies:* `follow.test.ts: a socket that dies and opens again costs one question`

#### Scenario: rung while hidden
- **WHEN** a hidden page is told that a round was called, and later somebody comes back to it
- **THEN** it asks only on coming back
- *Verifies:* `follow.test.ts: a hidden page that is rung asks when somebody comes back to it, and the first load does not ask twice`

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
