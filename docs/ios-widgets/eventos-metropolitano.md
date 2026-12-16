# Eventos Metropolitano — iPhone stadium widget

The prompt that builds an iPhone widget for the Claude app with the answer of
the Android app «¿Hay jaleo? Metropolitano»: is there an event at the stadium
today or tomorrow? The app and its own widget live in
[`lillo-android-apps`](https://github.com/jorgelillo7/lillo-android-apps/tree/master/apps/stadium-events);
the rules, texts and colours below come from there, and the feed is published by
[`jorgelillo7.github.io`](https://github.com/jorgelillo7/jorgelillo7.github.io).

How to place or change it: [`README.md`](README.md).

**Artifact:** <https://claude.ai/artifact/46dYa1nM5PV4vW8Zm3EgFj> (private to its owner)

## Against the Android widget

- The stadium picture, the extra line ("Jaleo desde las 19:00") and the list of
  next events in the large size are new.
- A "Ver evento" button opens the event's web page, as there is no iPhone app to
  open; a tap anywhere else opens the widget in Claude.
- It cannot send the evening-before reminder: these widgets have no
  notifications.

## How it turned out

- The feed, the rules for the day it answers and the colours follow the prompt.
- An event of several days leaves the list of next events while it is the answer,
  so its remaining days are not shown there.
- The large size has room for three of the four rows; the fourth is on the
  list's second page.

## Prompt

```text
Build a premium, beautiful iPhone Home Screen widget called "Eventos Metropolitano". It tells the neighbours of the Riyadh Air Metropolitano stadium in Madrid, many aged 50 to 70, whether there is an event there today or tomorrow. It must feel like a first-party Apple widget: one bold idea, perfect spacing, and an answer you can read in one second. All widget text is in Spanish, exactly as written below.

THE IDEA
A stadium seen from above, drawn as concentric oval rings of small seats around an empty pitch. The seats light up with the answer:
- quiet day: only a few seats lit, the rest very faint
- "busy": about half the seats lit
- "max": every seat lit
The picture carries the answer, so it also works on a tinted or clear Home Screen. It is a generic stadium: no crest, logo, club colours or likeness of the real building.

DATA
Public JSON, no key: https://jorgelillo7.github.io/stadium/events.json
Shape: { "version": 1, "events": [ { "id", "title", "kind": "match|final|concert|other", "level": "busy|max", "days": ["YYYY-MM-DD"], "either": bool, "time": "21:00" or null, "competition": text or null, "url" } ] }
- "either": true means the event is on ONE of its days, not fixed yet. Otherwise it is on ALL of them.
- The file changes once a day. Refresh every hour and keep the last good copy when offline.
- All dates and times are Europe/Madrid.

WHICH DAY IT ANSWERS
1. If today has an event, answer today ("Hoy"). Otherwise answer tomorrow ("Mañana").
2. Today's event stops counting 3 hours after its start time. With no time, it counts all day.
3. With several events on a day, a fixed date beats an "either" one, then "max" beats "busy".
4. The widget must change by itself at midnight and when today's event is over, without waiting for a download.

TEXT
1. Title, at the top, small bold capitals: "Eventos Metropolitano" ("Metropolitano" in small), so a stranger knows what the widget is about
2. Label, small semibold: "Hoy" or "Mañana"
3. Hero, large bold rounded, up to 2 lines:
   - fixed event: the kind, plus the time if there is one: "Partido · 21:00", "Concierto"
   - "either" event: "Puede haber partido"
   - no event: "Día tranquilo"
   Kinds: match = Partido, final = Final, concert = Concierto, other = Evento
4. Detail, regular, up to 2 lines, medium and larger: the short title, or "Nada en el estadio" when there is no event.
   Short title: drop a leading year, "Atlético de Madrid" becomes "Atlético", " vs " becomes " – ". Then add the competition in brackets, unless the title already contains it. Any competition containing "Champions" is just "Champions".
5. Extra line, medium and larger:
   - fixed event with a time: "Jaleo desde las 19:00", 2 hours before the start
   - "either" event: "Día por confirmar"
   - no event: "Próximo jaleo en 24 días", counted from today to the first possible day of the next event ("en 1 día" if it is one)
   - otherwise nothing

COLOUR
The whole background is the answer: a smooth, rich diagonal gradient from top left to bottom right, never muddy. Lit seats use the text colour, unlit seats the same colour at about 15%.
Light mode, text #1E1B18:
- no event, green: #8CC7A4 to #72B58E
- "busy", amber: #F2B544 to #E0A12E
- "max", coral: #E8705F to #D8604F
Dark mode, text #F4F1EA, with the lit seats in the accent:
- no event: #2B5A40 to #224A34, accent #93D3AE
- "busy": #6E5217 to #5A4212, accent #F6C453
- "max": #7A3229 to #632820, accent #F08A7E

SIZES: each one is its own composition
- Small: title, label and hero at the top left. The stadium is large and cropped by the bottom right corner, and never sits behind the text.
- Medium: text on the left, the whole stadium on the right, as tall as the widget allows.
- Large: the answer and the stadium on top. Below, "Próximos eventos" with the next 4 events after tomorrow, soonest first, one row per event, with no boxes. Leave out an "either" event that tomorrow's answer already shows. Each row has a small mark for its level, half filled for "busy" and full for "max", and two lines: the date, with the time or the number of days; then the kind and the short title without the competition. Two dates joined by "o" already say it is not fixed:
  "Sáb 9 o dom 10 ene" / "Partido · Atlético – Racing"
  "Miércoles 27 de enero · 21:00" / "Partido · Atlético – Fenerbahçe"
  "Jueves 24 de junio · 4 días" / "Concierto · Karol G"
- Extra large: the same as large, with more room for the stadium and all four events in view.
- Lock Screen: a circle with the day and one word ("Tranquilo", "Partido", "¿Partido?"); a rectangle with the day, the answer and the short title; an inline line "Mañana · Día tranquilo".

FINISH
- Generous margins, everything on one alignment grid, few text sizes with clear steps between them.
- Readability comes first: the hero is the largest text, nothing is under 13 pt, contrast is strong and no text is light grey.
- When the answer changes, the seats and text change with one short, soft animation. No other motion.
- No other buttons, and no emoji, shadows, gloss or decoration beyond the stadium.
- Before the first download: the title, "Cargando…" and "Buscando eventos…" on green, with all seats unlit.

TAP
- One button, a soft pill under the stadium: "Ver evento" opens the event's "url". On a quiet day it says "Ver eventos" and opens https://www.riyadhairmetropolitano.com/
- Small: the button is a round arrow in the bottom right corner.
- A tap anywhere else opens the widget in Claude, the rows of "Próximos eventos" included.

CHECK IT WITH THESE DATES
- 16 Dec 2026, 12:00: Mañana / Día tranquilo / Nada en el estadio / Próximo jaleo en 24 días, green, few seats lit
- 8 Jan 2027, 12:00: Mañana / Puede haber partido / Atlético – Racing (LaLiga) / Día por confirmar, amber, half lit
- 26 Jan 2027, 12:00: Mañana / Partido · 21:00 / Atlético – Fenerbahçe (Champions) / Jaleo desde las 19:00, coral, full
- 27 Jan 2027, 23:59: Hoy / Partido · 21:00, coral. One minute later: Mañana / Día tranquilo, green
- 23 Jun 2027, 12:00: Mañana / Concierto / Karol G, coral, full
```
