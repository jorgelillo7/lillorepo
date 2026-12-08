# Capability: chuck-jokes

A Telegram bot that serves Chuck Norris jokes (random or by category) via a
secured webhook and a persistent reply keyboard.

- **Source:** `packages/chucknorris_bot/bot/app.py`, `templates/index.html`,
  `static/` (icons from `scripts/generate_web_icons.py chucknorris-web`)
- **Verified by:** `packages/chucknorris_bot/bot/tests/test_app.py`

---

### Requirement: Webhook is secret-gated

The webhook SHALL reject requests without the correct
`X-Telegram-Bot-Api-Secret-Token` (401) and accept correct ones (200).

#### Scenario: secret enforcement
- **WHEN** the secret is wrong **THEN** 401
- **WHEN** it is correct **THEN** 200
- *Verifies:* `test_wrong_secret_returns_401`, `test_correct_secret_returns_200`

### Requirement: Every deploy re-registers the webhook

The deploy's post-deploy step (`setup_commands.py` with `CHUCKNORRIS_BOT_URL`)
SHALL register the webhook with the current secret and `allowed_updates
["message"]`, and fail the deploy when Telegram refuses it, so a rotated
secret never leaves the bot deaf.

#### Scenario: setup
- **WHEN** the setup runs with a URL **THEN** the webhook is set for messages
  only; **WHEN** Telegram refuses it **THEN** the step exits non-zero
- *Verifies:* `test_setup_registers_the_webhook_for_messages_only`,
  `test_setup_fails_the_deploy_when_telegram_refuses_the_webhook`

### Requirement: Help, start and menu show the persistent keyboard

`/help`, `/start` and `/menu` SHALL send the welcome text plus a persistent reply
keyboard exposing the fact categories (🎲 Random, 💻 Dev, …): 🎲 Random alone
on the first row in blue (`style: primary`), the four categories two per row
under it, and a placeholder in the input field.

#### Scenario: keyboard attached
- **WHEN** `/help`, `/start` or `/menu` is received
- **THEN** the reply carries `is_persistent: true` and the category buttons,
  Random first and highlighted, with a placeholder
- *Verifies:* `test_help_attaches_persistent_reply_keyboard`,
  `test_start_attaches_persistent_reply_keyboard`

### Requirement: Jokes by command and by keyboard label

Both slash commands (`/random`, `/science`, `/food`, `/animal`, `/dev`) and the
keyboard labels SHALL fetch a joke — random with no category, or the mapped
category — and reply with the text. `/version` SHALL return the commit + deploy
time injected by CI. Unknown commands, messages without text, and empty bodies
SHALL be ignored (200, no send). A `@botname` suffix SHALL still be parsed.

#### Scenario: dispatch, version, and ignored inputs
- **WHEN** a command or keyboard label maps to a category **THEN** `_fetch_joke`
  is called with that category (or `None` for random) and the joke is sent
- **WHEN** `/version` **THEN** the commit + deploy time are returned
- **WHEN** the input is unknown / has no text / is an empty body
- **THEN** it is ignored with no send
- *Verifies:* `test_reply_keyboard_label_dispatches_joke`, `test_random_fetches_and_sends`,
  `test_category_command_fetches_with_category`, `test_version_returns_commit_and_deploy_time`,
  `test_unknown_command_is_ignored`, `test_message_without_text_is_ignored`,
  `test_empty_body_does_not_crash`, `test_command_with_botname_suffix_is_parsed`

### Requirement: Joke fetch degrades gracefully

`_fetch_joke` SHALL call the jokes API (appending `category=` when given) and,
on any error, return a safe fallback line rather than propagating.

#### Scenario: fetch, category param, error fallback
- **WHEN** the API returns a joke **THEN** its value is returned
- **WHEN** a category is given **THEN** the request carries `category=<cat>`
- **WHEN** the request raises **THEN** a Chuck-Norris fallback string is returned
- *Verifies:* `test_fetch_joke_returns_joke`, `test_fetch_joke_with_category_appends_param`,
  `test_fetch_joke_handles_error`

### Requirement: The landing page has a home-screen identity

The landing page SHALL name itself "ChuckBot" and link an apple-touch-icon and
a web app manifest, so a phone adding it to the home screen shows Chuck's icon
and a short name instead of the title's first letter and the full title. Every
icon the manifest lists SHALL be served.

#### Scenario: added to a home screen
- **WHEN** `/` renders **THEN** it carries `apple-mobile-web-app-title`
  "ChuckBot", an apple-touch-icon that is served, and the manifest link
- **WHEN** `/manifest.webmanifest` is requested **THEN** it is
  `application/manifest+json` with short name "ChuckBot" and 192, 512 and
  maskable icons that all resolve
- *Verifies:* `test_the_landing_page_names_and_icons_itself_for_the_home_screen`,
  `test_the_manifest_names_the_bot_and_serves_every_icon`

### Requirement: The landing page runs no script and loads nothing from elsewhere

The landing page SHALL run no script (`script-src 'none'`), carry its one
`<style>` by nonce and no `style` attribute, and serve its two typefaces from
`static/fonts/`, so the CSP allows fonts from the site only. It is one page
with one exit, the Telegram link: nothing on it needs code or a third party.

#### Scenario: the page and its policy
- **WHEN** `/` renders **THEN** the CSP says `script-src 'none'` and
  `font-src 'self'`, names no Google host, the `<style>` carries the nonce,
  and both font files are served
- *Verifies:* `test_the_landing_sends_the_security_headers_and_a_strict_csp`,
  `test_the_landing_has_landmarks_real_headings_and_share_metadata`,
  `test_the_landing_serves_its_own_fonts_and_loads_nothing_from_google`
