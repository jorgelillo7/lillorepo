# chucknorris_bot

A Telegram bot that delivers Chuck Norris facts on demand, powered by [chucknorris.io](https://api.chucknorris.io).

> **Disclaimer**: This should probably live in its own GCP project. It doesn't. Couldn't be bothered.

## El bot

[<img src="docs/01-menu.png" width="380" alt="ChuckBot en Telegram">](docs/01-menu.png)

<sub>Menú de categorías: cada botón pide un chiste de esa categoría a
chucknorris.io.</sub>

## Commands

| Command | Description |
|---|---|
| `/start` | Welcome message + command list |
| `/help` | Show command list |
| `/random` | Random fact |
| `/science` | Science fact |
| `/food` | Food fact |
| `/animal` | Animal fact |
| `/dev` | Developer fact |
| `/version` | Deployed bot version (commit + deploy time) |

## Development & deployment

Run/test/deploy commands, webhook registration and `.env` configuration live
in [`OPERATIONS.md`](OPERATIONS.md).

The landing page (`bot/templates/index.html`) can be added to a phone's home
screen as "ChuckBot" with its icon, a cowboy boot kicking a speech bubble
(no likeness of anyone); the icons in `bot/static/` come from
`python3 scripts/generate_web_icons.py chucknorris-web`, cut from the Gemini
master in `scripts/web_icons/`.

[<img src="docs/02-landing.png" width="600" alt="The ChuckBot landing page: the boot, the wordmark and a drawn Telegram chat">](docs/02-landing.png)

Its design (colours from the icon, the faces, the rules that keep it
script-free) is in [`DESIGN.md`](DESIGN.md).

## Origin

This bot started life on **6 October 2015** as a Node.js + Express experiment — the first commit message was literally *"appbot example"*. Back then it ran on Heroku, used a Bootstrap landing page, and was wired up as a proof of concept for the Telegram Bot API, Node.js and Heroku all at once. It lived quietly in a repository of its own, `jorgelillo7/ChuckNorrisJokesBot` (since deleted), for nearly a decade.

Fast-forward to 2026: same bot, same jokes API ([chucknorris.io](https://api.chucknorris.io)), completely different stack. Node.js → Python/Flask. Heroku → Google Cloud Run. Standalone repo → monorepo managed by Bazel. The Heroku `Procfile` is gone; so is the jQuery-flavoured landing page. What remains is the same silly idea, now sharing infrastructure with a Biwenger fantasy football analyzer because, well, why not.
