---
name: ChuckBot
description: Landing page of a Telegram bot that answers with Chuck Norris facts
colors:
  brick: "#8f231b"
  brick-deep: "#5e140f"
  brick-card: "#74190f"
  line: "#a5463c"
  cream: "#fbf1e4"
  cream-2: "#f1cdb6"
  leather: "#e2ad72"
  ink: "#2a1410"
  ink-2: "#6b3a2c"
typography:
  display:
    fontFamily: Bevan
    use: the wordmark and the section titles
  text:
    fontFamily: Archivo
    fontWeight: "400–700"
    use: everything else, command names included
---

## Overview

One page for one action: open the bot in Telegram. The most characteristic
thing in the bot's world is the exchange itself (you send `/random`, he
answers), so the hero shows it: a drawn Telegram chat with two questions, two
facts and the bot's own keyboard under them.

The look comes from the icon: a cowboy boot mid-kick on a brick-red tile, with a
cream speech bubble. Brick for the page, leather for the accents, cream for the
text and the chat. It is a poster, not a product page: one slab face, big.

## Colours

| Token | Value | Role |
|---|---|---|
| `--brick` | `#8f231b` | The hero, `theme-color`, the manifest's colours |
| `--brick-deep` | `#5e140f` | The rest of the page |
| `--brick-card` | `#74190f` | Command cards |
| `--line` | `#a5463c` | Hairlines and card edges (decorative, not control edges) |
| `--cream` | `#fbf1e4` | Titles and the chat's paper; the button's fill |
| `--cream-2` | `#f1cdb6` | Running text on brick |
| `--leather` | `#e2ad72` | Command names, dates, the focus ring, your own messages |
| `--ink` / `--ink-2` | `#2a1410` / `#6b3a2c` | Text and times inside the chat |

Checked pairs: cream on brick 7.8:1, cream-2 on brick 5.8:1 and on the deep
brick 8.9:1, leather on a card 5.5:1, ink-2 on leather 4.6:1, the button's
deep brick on cream 11.9:1. The page has one scheme (`color-scheme: dark`):
it is red in both, like the icon.

## Typography

Two families, latin subsets served from `bot/static/fonts/` with their OFL:

- **Bevan**, a heavy slab, for the wordmark (`clamp(3rem, 1.6rem + 7vw,
  6.5rem)`) and the section titles. Never in running text.
- **Archivo** at 400–700 (the width axis pinned to normal when subsetting) for
  everything else, command names included: they are the names of keys, not code.

Neither has a Reserved Font Name, which is why Bevan and not Alfa Slab One: a
subset is a modified font under the OFL, and a reserved name may not travel
with it.

## Layout

- `.wrap`, 66rem, 1.25rem gutters.
- **Hero** on `--brick`: the boot, the wordmark, the tagline and the one button
  on the left; the chat on the right from 56rem, under them on a phone.
- **Commands**: one card per command, an auto-fill grid of 14rem.
- **The history** is a two-stop timeline, 2015 and 2026: it really is a
  sequence.
- **Footer**: two plain sentences, no separators.

## Icons

An inline sprite at the top of `<body>` (dice, flask, burger, paw, code), drawn
in `currentColor` and hidden from assistive technology. No emoji: the bot's
keyboard in Telegram has them, the page draws the same keys with icons.

## Rules

- **One exit.** The Telegram button is the only action; no nav bar.
- **No script.** `script-src 'none'` stays; the page needs none.
- **No style attributes.** The one `<style>` carries the request's nonce; a
  `style="…"` would be blocked.
- **Nothing from elsewhere.** Fonts and icons are the site's own; `font-src
  'self'`.
- Copy is in English, like the bot.
- No hover lifts, no glows, no entrance animations.
