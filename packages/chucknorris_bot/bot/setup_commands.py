"""Post-deploy hook: registers the bot commands, resets the menu button and,
with `CHUCKNORRIS_BOT_URL` set, the webhook (only `message` updates).

  python3 packages/chucknorris_bot/bot/setup_commands.py

Requires TELEGRAM_BOT_TOKEN, and TELEGRAM_WEBHOOK_SECRET for the webhook, in the
environment (or .env file). Exits non-zero when Telegram refuses either.
"""

import os
import sys

from core.sdk.telegram import configure_bot_commands, set_webhook
from packages.chucknorris_bot.bot import config

COMMANDS = [
    {"command": "random", "description": "Random Chuck Norris fact"},
    {"command": "science", "description": "Science fact"},
    {"command": "food", "description": "Food fact"},
    {"command": "animal", "description": "Animal fact"},
    {"command": "dev", "description": "Developer fact"},
    {"command": "menu", "description": "Bring the buttons back"},
    {"command": "version", "description": "Deployed bot version"},
    {"command": "help", "description": "Show all commands"},
]


def main():
    token = config.TELEGRAM_BOT_TOKEN
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN not set.", file=sys.stderr)
        sys.exit(1)

    print("Configuring commands + resetting menu button to default…")
    if not configure_bot_commands(token, COMMANDS):
        print("ERROR: Telegram refused the commands.", file=sys.stderr)
        sys.exit(1)

    bot_url = os.getenv("CHUCKNORRIS_BOT_URL", "").strip()
    if bot_url:
        secret = config.TELEGRAM_WEBHOOK_SECRET
        if not secret:
            print("ERROR: TELEGRAM_WEBHOOK_SECRET required.", file=sys.stderr)
            sys.exit(1)
        print(f"Setting webhook → {bot_url}")
        if not set_webhook(token, bot_url, secret, allowed_updates=["message"]):
            print("ERROR: Telegram refused the webhook.", file=sys.stderr)
            sys.exit(1)
    else:
        print("Skipping webhook (CHUCKNORRIS_BOT_URL not set).")

    print("Done.")


if __name__ == "__main__":
    main()
