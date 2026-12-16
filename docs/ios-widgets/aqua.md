# Aqua — iPhone hydration widget

The prompt that builds Aqua, a water-tracking widget for the Claude app on
iPhone, and how the result differs from what it asks for. How to place or change
it: [`README.md`](README.md).

**Artifact:** <https://claude.ai/artifact/1CYwWoLd77wCobrXj123nB> (private to its owner)

## Prompt

```text
Build a premium, minimal iPhone hydration widget called "Aqua". It must feel like a first-party Apple widget: soft blue and white, clean, and readable in one second. All widget text is in English, exactly as written below.

THE IDEA
A simple glass, slightly narrower at the bottom, that fills with water as I log it: empty at 0 ml, full at the goal. Small marks on its side every 1,000 ml. The water level is the data, so it also works on a tinted or clear Home Screen.

THE COUNT
- Daily goal: 4,000 ml.
- Quick-add buttons: +150, +250 and +500 ml, and an undo button that removes the last one added today.
- Going over the goal is allowed: the total keeps counting, the glass stays full and the percentage stays at 100%.
- It starts again from 0 at midnight. Keep the past days for the 7-day bars.

REMINDER TIMES
- One every 75 minutes from 08:00, none after 22:00: 08:00, 09:15, 10:30 ... 21:45.
- Show the time of the next one. After the last one, or once the goal is reached, show tomorrow's first: "08:00 tomorrow".
- The widget only shows the time; it cannot send notifications.

TEXT
- Label: "Water today"
- Hero, large bold rounded: "1,250 ml"
- Left: "2,750 ml left", or "Goal reached"
- Progress: "31%", and "31% of 4,000 ml" in large
- Reminder: "Next 14:15"; in large, "Next reminder" over the time

COLOUR
- Light: ground #FFFFFF, text #0F2A4A, accent #1A62B0, buttons #DCEBFB, water #5AA9F2 with a lighter wave #A9D1FA, glass #EEF5FD with the outline #9CC6F0.
- Dark: ground #0E1624, text #EAF3FF, accent #6CB4F5, buttons #1C3150, water #3B8BE0 with the wave #2A5E9C, glass #16263D with the outline #3E6A9E.

SIZES
- Small: label, hero, what is left, a small glass and one button, +250. No undo.
- Medium: the glass on the left; label, percentage, hero, what is left, the next reminder and all the buttons on the right.
- Large: the text and the next reminder beside a tall glass. Below, "Last 7 days" with one bar per day, as full as that day was, and all the buttons at the bottom.
- Extra large: the same, plus today's reminder times, the next one highlighted and the past ones faded.
- Lock Screen: a ring with the percentage; a rectangle with the amount, the next reminder and a progress bar; an inline line "Water 1,250 ml".
- Control (Control Center / Action button): "Add 250 ml", with today's total.

FINISH
- It changes by itself at each reminder time and at midnight. No internet needed.
- Generous margins, one alignment grid, few text sizes, strong contrast.
- One soft animation when the water rises and the number changes. No emoji, shadows or gloss.

CHECK IT WITH THESE VALUES
- 0 ml at 07:00: empty glass, 4,000 ml left, Next 08:00
- 1,250 ml at 14:00: 2,750 ml left, 31%, Next 14:15
- 4,000 ml at 18:00: full glass, Goal reached, 100%, 08:00 tomorrow
- 1,250 ml at 21:50: 08:00 tomorrow
```

## How it turned out

- The goal, the 75 minutes and the 08:00 to 22:00 window are fixed in the code:
  these widgets have no settings. They are changed by asking Claude.
- For real alerts, use the Clock or Reminders app.
- The prompt above was written from the published widget, so both agree.
