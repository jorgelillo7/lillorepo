# Aqua — iPhone hydration widget

The prompt that builds Aqua, a water-tracking widget for the Claude app on
iPhone, and how the result differs from what it asks for. How to place or change
it: [`README.md`](README.md).

**Artifact:** <https://claude.ai/artifact/1CYwWoLd77wCobrXj123nB> (private to its owner)

## Prompt

```text
Build a minimal iPhone hydration widget called Aqua.

Create a beautiful, native iOS-inspired interface with a soft blue and white colour palette.

Features:

* Daily water goal of 4,000 ml (customisable).
* A beautiful glass illustration that visually fills up as water is logged.
* Show today's water intake, remaining amount and daily progress.
* Quick-add buttons for 150 ml, 250 ml and 500 ml.
* Default reminder every 75 minutes, with customisable start/end times.
* Notifications reminding me to drink water.
* Daily progress resets automatically.
* Show the next reminder time.

Make the design extremely clean, modern and minimal, with subtle animations and a premium Apple-like aesthetic
```

## How it turned out

- The goal, the 75-minute reminder interval and the 8:00–22:00 window are fixed
  in the code. They are changed by asking Claude.
- The widget cannot send notifications: it only shows the time of the next
  reminder. For real alerts, use the Clock or Reminders app.
- The texts are in English ("Water today", "Goal reached").
- The small size has one quick-add button, 250 ml; the others have the three,
  and an undo.
- The large size adds a bar for each of the last 7 days.
