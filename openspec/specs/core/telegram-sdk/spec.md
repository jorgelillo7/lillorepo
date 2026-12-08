# Capability: telegram-sdk

Shared Telegram helpers every bot/service uses: message delivery, command
parsing, and webhook validation/extraction.

- **Source:** `core/sdk/telegram.py`
- **Verified by:** `core/tests/test_telegram_notifier.py`

---

### Requirement: Message delivery

`send_telegram_message` SHALL POST with `parse_mode=HTML` and link previews off
(`link_preview_options`, which replaced `disable_web_page_preview` in Bot API
7.0), return `True` once delivered and `False` on a failure (logged) so callers
can choose to swallow or re-raise. (A raising variant,
`send_telegram_message_or_raise`, exists for callers that must surface delivery
failures — see auto-bid / daily-digest specs.)

A text over Telegram's 4096-character limit SHALL go out in parts cut on line
breaks, the keyboard on the last part: a cut inside an HTML tag would make
Telegram refuse the whole message. A part Telegram cannot parse as HTML SHALL
be sent once more as plain text, so it arrives without its formatting rather
than not at all. Photo and animation captions are plain text unless a
`parse_mode` is given.

#### Scenario: success, long text, failure signal
- **WHEN** a message is sent **THEN** it posts as HTML, previews off, returns True
- **WHEN** the text exceeds 4096 chars **THEN** it goes in parts of at most 4096,
  cut on line breaks, each tag closed in its part, the keyboard on the last
- **WHEN** the API returns 4xx/5xx **THEN** it returns False and logs the failure
- **WHEN** Telegram cannot parse the HTML **THEN** the text is resent once,
  plain
- **WHEN** a photo carries a caption **THEN** it is sent without `parse_mode`
- *Verifies:* `test_send_telegram_message_success`,
  `test_a_long_message_goes_out_in_parts_cut_on_line_breaks`,
  `test_split_message_cuts_a_single_overlong_line_hard`,
  `test_send_telegram_message_returns_false_and_logs_on_api_failure`,
  `test_html_telegram_cannot_parse_is_sent_again_as_plain_text`,
  `test_a_photo_caption_is_plain_text_by_default`

### Requirement: Calls fail safely

Every Bot API call SHALL go through one helper that never logs the request URL
or a `requests` error's text, both of which hold the bot token; it logs the
method, the HTTP status and Telegram's own `error_code` and `description`. A
429 SHALL be waited out (`retry_after`, at most 10 s) and sent once more,
since Telegram refused it; a timeout or a broken connection SHALL NOT be
retried, since the call may have gone through. A file download that fails
raises an error without the URL. `set_webhook`, `register_bot_commands`,
`delete_bot_commands` and `configure_bot_commands` SHALL return whether
Telegram accepted the call, so the deploy's setup scripts exit non-zero on a
refusal; an empty command list clears the scope with `deleteMyCommands`. The
edit and callback-answer helpers SHALL return whether Telegram took the call.
The plain-text resend drops only the tags Telegram's HTML knows, so a stray
`<` in outside text keeps what follows it, and the webhook secret is compared
as bytes, so a non-ASCII header is refused rather than raising.

#### Scenario: no token in the logs, one resend on a 429
- **WHEN** a call fails on the network or with a 4xx **THEN** the token appears
  in no log record
- **WHEN** Telegram answers 429 with `retry_after` **THEN** it is waited out and
  the call sent once more
- **WHEN** the call times out **THEN** it is not sent again
- **WHEN** a file download fails **THEN** the raised error holds no token
- **WHEN** `setWebhook` is refused **THEN** `set_webhook` returns False; it
  always sends `allowed_updates`
- **WHEN** a scope gets no commands **THEN** they are cleared, not set to `[]`
- *Verifies:* `test_a_failed_call_never_logs_the_token`,
  `test_a_429_waits_and_sends_once_more`, `test_a_timeout_is_not_sent_again`,
  `test_download_telegram_file_raises_when_getfile_refuses`,
  `test_set_webhook_says_when_telegram_refuses`,
  `test_an_empty_command_list_clears_the_scope`,
  `test_a_stray_lt_keeps_the_text_after_it_in_the_plain_resend`,
  `test_a_non_ascii_secret_header_is_refused_not_an_error`,
  `test_edit_and_answer_helpers_say_whether_telegram_took_them`

### Requirement: Rich messages fall back to text

`send_rich_message` SHALL send rich-message HTML with `sendRichMessage`
through the same safe call, and when Telegram refuses it, or it is longer than
32768 characters, SHALL send the caller's text instead as an ordinary HTML
message, so a client or a tag the API does not take costs the format, never
the message. `rich_table` builds a compact striped table whose numeric columns
are right-aligned and whose total row spans every column but the last;
`rich_paragraphs` turns message text into paragraphs, a blank line between
two, a `<br>` for each line break. `NBSP` joins a value to its unit so a cell
never breaks "4,08 M".

#### Scenario: a rich message, or its text
- **WHEN** Telegram accepts the rich message **THEN** no text is sent
- **WHEN** Telegram refuses it **THEN** the fallback text is sent
- **WHEN** it is over the limit **THEN** only the text is sent
- **WHEN** text has a blank line and line breaks **THEN** it becomes two
  paragraphs with `<br>`; a table's total spans all but the last column
- *Verifies:* `test_a_rich_message_goes_out_as_html_content`,
  `test_a_refused_rich_message_is_sent_as_its_text_fallback`,
  `test_a_rich_message_over_the_limit_goes_straight_to_text`,
  `test_rich_paragraphs_turn_blank_lines_into_paragraphs_and_breaks_into_br`,
  `test_a_rich_table_aligns_numbers_right_and_spans_the_total_label`

### Requirement: Command parsing

`parse_command` SHALL normalise a message into a bare command: strip the
`@botname` suffix, lowercase, strip arguments, and return `""` for empty or
whitespace-only input.

#### Scenario: normalisation cases
- **WHEN** the text is "/Random@mybot" / "/HELP" / "/cmd arg" / "" / "   "
- **THEN** "/random" / "/help" / "/cmd" / "" / ""
- *Verifies:* `test_parse_command_strips_botname`, `test_parse_command_lowercases`,
  `test_parse_command_strips_arguments`, `test_parse_command_empty_string`,
  `test_parse_command_whitespace_only`

### Requirement: Webhook validation and extraction

`validate_webhook_secret` SHALL accept a matching secret header and reject a
mismatch or empty header. With no secret configured it SHALL reject every
request: an unset secret closes the webhook rather than matching an empty
header. `extract_webhook_update` SHALL pull `(chat_id, text)`
from a normal update, stripping text whitespace, and handle an empty body or a
missing text key without crashing.

#### Scenario: secret and update extraction
- **WHEN** the secret header matches / mismatches / is empty
- **THEN** validation passes / fails / fails
- **WHEN** no secret is configured **THEN** every request fails, empty header
  included
- **WHEN** the update is normal / empty / has whitespace / has no text key
- **THEN** it extracts / degrades safely (no crash), stripping whitespace
- *Verifies:* `test_validate_webhook_secret_match`,
  `test_validate_webhook_secret_mismatch`, `test_validate_webhook_secret_empty_header`,
  `test_validate_webhook_secret_unconfigured_rejects_everything`,
  `test_extract_webhook_update_normal`, `test_extract_webhook_update_empty_body`,
  `test_extract_webhook_update_strips_text_whitespace`,
  `test_extract_webhook_update_no_text_key`
