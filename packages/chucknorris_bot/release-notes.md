# chucknorris_bot — Release Notes

Chuck Norris doesn't need release notes. Release notes need Chuck Norris.

### **v1.4 - Chuck Norris Doesn't Lose His Buttons (December 2026)**

* **🐕 A dog for Animal**, since the paw prints vanished on a dark theme.
* **⌨️ `/menu`** brings the keyboard back, as in the league bot.

### **v1.3 - The Boot Comes First (2 December 2026)**

The bot didn't change. Its front door did.

* **🥾 A new landing page**: brick red and leather from the icon, a slab wordmark, and a drawn Telegram chat that shows what you get before you open it.
* **⌨️ The keyboard, explained**: every command as the key you tap, with what it answers.
* **🔒 Nothing from elsewhere**: the fonts are served by the site, so the page asks Google for nothing and still runs no script.

### **v1.2 - Chuck Norris Doesn't Need Permissions (29 September 2026)**

Chuck didn't change. The walls around him did.

* **🪪 Its own account**: the bot used to run with Editor on the whole project — for a joke bot. It runs as `run-chucknorris-bot` now and can read one thing: its own secret.
* **🗝️ Its own secret**: `chucknorris-secrets`, one JSON. Its first version was stored truncated and the bot was down for about eight minutes before it was fixed — the reason the runbooks now say never to pipe a secret through the shell.
* **🔒 Small hardening**: an unset webhook secret no longer lets every request through; log lines carry a real severity; Python 3.14, and a colder start that is twice as quick.

### **v1.1 - Now With a Paper Trail (26 July 2026)**

The bot didn't change — reality did. It got its first written contract and its behaviour is now documented like a grown-up service, even though it tells jokes for a living.

* **📐 A behaviour spec (the headline)**: `openspec/specs/chucknorris_bot/chuck-jokes/spec.md` pins what the bot must do — secret-gated webhook, persistent keyboard, command/label dispatch, `/version`, and the graceful fallback when `chucknorris.io` is down — each scenario linked to the test that verifies it. The joke about it living in the wrong GCP project is still true; now it's *documented* as true.
* **📊 Real coverage numbers**: rode the repo-wide `bazel coverage` fix — the bot's suite (18 tests: auth, routing, empty bodies, error fallback) now reports honest line coverage instead of a false zero.
* **🔗 Ops points at the spec**: `OPERATIONS.md` now links the behaviour spec for the *what* and keeps only the *how*.

---

### **v1.0 - The Resurrection (2015 → Cloud Run)**

A joke bot from 2015, dragged out of retirement and dropped onto Cloud Run — freeloading on the `biwenger-tools` GCP project and Artifact Registry, because standing up a second project for a Chuck Norris bot would be, in the words of the README, more effort than anyone could be bothered with.

* **💬 On-demand facts**: `/random`, `/science`, `/food`, `/animal`, `/dev` — plus a persistent reply keyboard so the categories sit under the input field. `/start` and `/help` show the menu; `/version` reports the deployed commit.
* **🔐 Secured webhook**: the Telegram webhook validates the `X-Telegram-Bot-Api-Secret-Token`; anything without it gets a 401, anything from the wrong chat is silently ignored.
* **🛟 Fails funny, not hard**: if the upstream jokes API is unreachable, the bot returns a safe Chuck-Norris-flavoured fallback line instead of crashing. Empty bodies and text-less messages are shrugged off.
* **♻️ Zero new infrastructure**: same `python_service` Bazel macro, same CI pipeline, same cost model as everything else — a whole extra service for the price of a `BUILD.bazel`.
