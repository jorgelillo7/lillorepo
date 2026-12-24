# Telegram Bot API — what the bots rely on

The Bot API behaviours the league bot (`packages/biwenger_tools/bot/`) and the
Chuck Norris bot depend on, and the traps each one hid. The shared client is
`core/sdk/telegram.py`; La penúltima's bot follows the same rules in its own Worker
(`packages/penultima/src/bot.ts`), in the owner's private chat only; behaviour is specified in
`openspec/specs/biwenger_tools/telegram-commands/` and `.../draft/`. How to
run and deploy the bots is in each package's `OPERATIONS.md`.

## Which messages a bot sees

- **Privacy mode is on** (BotFather's default). In a group the bot receives
  commands (`/x`, `/x@bot`), replies to its own messages, callback taps and
  service messages, but **not** plain text — unless it is an **admin** of
  that group. Private chats always deliver everything.
- A **reply-keyboard** tap arrives as plain text (the button's label). So a
  reply keyboard only works in a group where the bot is an admin; where it is
  not, use **inline** buttons (`callback_data`), which always reach it.
- Where the bot is an admin it reads every message, so the webhook must stay
  deaf to chatter: the bot routes a group message only if it starts with `/`
  or is **exactly** one of that chat's keyboard labels. Anything else is
  dropped before any api call.

## A group becomes a supergroup, and its id changes

Making the bot an admin (and several other settings) turns a basic group into
a **supergroup with a new id** (`-100…`). From then on:

- Every send to the old id fails with `400 Bad Request: group chat was
  upgraded to a supergroup chat`, carrying `parameters.migrate_to_chat_id`.
- Inline buttons on messages sent **before** the upgrade still report the
  **old** chat id when tapped.
- Telegram posts a service message on each side: `migrate_to_chat_id` in the
  old group, `migrate_from_chat_id` in the new one.

The bot handles that notice for allowlisted public groups: the access and the
label move to the new id and the owner is told (spec `telegram-commands`, "A
member group keeps its access when it becomes a supergroup"). The **owner
chat and the draft group are configuration** (`chat_id` and `draft_chat_id` in
the `biwenger-telegram` secret): if either is upgraded, the bot only logs a
warning, and the secret must be updated by hand.

To find the new id of an upgraded group by hand, `getChat` on the old id does
**not** say; a harmless `sendChatAction` (`typing`) on the old id returns the
error with `migrate_to_chat_id`.

## Command menus (`/` list)

- `setMyCommands` takes a **scope**; Telegram shows the narrowest one that
  matches. The bot uses: default (empty, so unknown groups see nothing),
  `all_private_chats` (the public set), `chat` for the owner chat and the
  draft group.
- `bot/setup_commands.py` runs after every bot deploy and rewrites those
  scopes. A **group added to the public allowlist** gets its own `chat` scope
  when it is authorized, which the deploy does not touch: `/menu` in that
  group registers it again, so it follows the public set.
- The deploy step ("Refresh bot commands + webhook") makes a dozen calls to
  Telegram; a network blip ("Telegram call failed before an answer") fails
  the step even though the services are already serving. Check the revisions
  and `getWebhookInfo`, then `gh run rerun <id> --failed`.
- The webhook must be set with `allowed_updates=["message",
  "callback_query"]` (the setup script does it): a bare `setWebhook` keeps the
  previous list, and one without `callback_query` drops every button tap.

## Keyboards and buttons

- `build_reply_keyboard` pins a reply keyboard (`is_persistent`,
  `resize_keyboard`, an input placeholder of at most 64 characters). It stays
  until replaced or removed with `{"remove_keyboard": true}`. `/menu` sends it
  again in every chat and every bot.
- Buttons, reply and inline, accept `style`: `primary` (blue), `success`
  (green), `danger` (red).
- `callback_data` is at most **64 bytes**. Buttons outlive their moment, so a
  button that acts carries what it is for (the draft's `d:<tg>:<player>:<pick>`
  names the tapper and the pick number, and the api refuses it once that pick
  has passed).
- A callback must be answered (`answerCallbackQuery`) or the client shows a
  spinner; a short `text` there is a toast only the tapper sees.

## Messages only one person sees (ephemeral)

`ephemeral_message_parameters` on `sendMessage` shows a message, inside the
group, to one user:

- `receiver_user_id` works only where the bot is an **admin**;
  `callback_query_id` works for any bot, within **15 s** of the tap.
- Delivery is **not guaranteed** and the result's `message_id` is 0: never
  rely on it alone. In the draft, ambiguous-pick candidates go public if the
  private send fails; the turn's "Tu situación" has no public copy, and the
  💡 button on the turn message asks for it again.
- Not verified live: editing an ephemeral message, and an ephemeral reply via
  `callback_query_id` after the callback was already answered. The code
  falls back safely in both cases.

## Formatting

- Ordinary messages use `parse_mode: HTML`, at most **4096** characters per
  message (`split_message` splits longer text). `<blockquote expandable>`
  works and is used for the collapsible sections of the owner's `/help`.
- **Rich messages** (`sendRichMessage`, `rich_message: {"html": …}`, up to
  32768 characters) render tables (`rich_table`). `editMessageText` accepts
  `rich_message` too, which is how `/estado` refreshes in place;
  "message is not modified" counts as success. A refused rich message falls
  back to plain HTML text. They are worth it for tables, not for a few lines
  that bold and emoji already carry.
- A `429` carries `retry_after`; the client waits it out (capped) and resends
  once.
