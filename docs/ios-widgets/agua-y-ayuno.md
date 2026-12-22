# Agua y ayuno — iPhone water and fasting widget

The prompt that builds Agua y ayuno, a widget for the Claude app on iPhone that
tracks the water of the day and an intermittent fast, and how the result differs
from what it asks for. How to place or change it: [`README.md`](README.md).

**Artifact:** <https://claude.ai/artifact/1CYwWoLd77wCobrXj123nB> (private to its owner)

## Prompt

```text
Build a beautiful painted iPhone widget called "Agua y ayuno": the water I drink today, and my intermittent fast. Soft blue and white, crafted like a fine object, and readable in one second. All widget text is in Spanish, exactly as written below, with Spanish number format (1.250) even if the phone is in another language.

THE IDEA
An old soda siphon of cut glass with a chrome head stands on a white marble counter, against a pale blue wall lit from a window on the left. It fills with cobalt blue water as I log it: clear glass at 0 ml, full at the goal. Marks on its side every 500 ml. The quick-add buttons are glass tumblers on the counter, taller for a larger amount. The fast is a white enamel sign with a small round lamp: the traffic light.

THE WATER
- Daily goal: 4,000 ml.
- Quick-add buttons: +150, +250 and +500 ml, and "Deshacer", which removes the last one added today.
- Going over the goal is allowed: the total keeps counting, the siphon stays full and the percentage stays at 100%.
- It starts again from 0 at midnight. Keep the past days for the 7-day view.

THE NEXT GLASS
- One every 75 minutes from 08:00, none after 22:00: 08:00, 09:15, 10:30 ... 21:45.
- Show the time of the next one: "Próximo vaso 14:15". After the last one, or once the goal is reached, show tomorrow's first: "Mañana, 08:00".
- The widget only shows the time; it cannot send notifications.

THE FAST
- 14 hours, with the eating hours from 11:00 to 21:00. The title shows the hours: "Ayuno 14 h".
- One button: "Empezar" starts the fast now, "Terminar" ends it.
- While fasting: a red lamp, a live countdown of the hours left, and the time when the fast ends: "Libre a las 11:40" ("Libre 11:40" in small). The countdown never runs past its end.
- Once the 14 hours are over: a green lamp and "Ya puedes comer", until I tap "Terminar".
- With no fast running: a green lamp and "Puedes comer" in the eating hours, an amber lamp and "Toca ayunar" outside them. After a full fast that ended before 11:00 it is green too.
- A wrong tap can be taken back for 10 minutes: starting again goes on with the fast just ended, and ending one just started drops it.

TEXT
- Label: "Agua hoy"
- Hero, large and bold: "1.250 ml"
- Left: "Faltan 2.750 ml", or "Meta cumplida"
- On the sign in large, with no fast running: "Comer de 11 a 21 h"
- One typeface: the system font, condensed.

COLOUR
- The same picture in light and dark mode.
- Wall #D3E3F5, cobalt for the figures #123A8C, text #16305F, secondary #4A5672, sign white.
- Lamp: red #D22B33, green #27A862, amber #F4B02A. The button's word takes the darker tone of the lamp: #7A0F16, #0C5A30, #9A6205. Each lamp has its own symbol: a bar, a tick, a clock.

SIZES
- Small: the siphon with +250 on it; the amount and "Agua hoy"; the sign with title, state and button. No undo.
- Medium: the siphon on the left; label, hero, what is left, the next glass and the three tumblers in the middle; the sign and "Deshacer" on the right.
- Large: a tall siphon with the label and the hero etched on the glass; the sign, a plate with the next glass and the three tumblers on the right; what is left and "Deshacer" carved in the marble.
- Extra large: the same, under a shelf with one tumbler per day for the last 7 days, as full as that day was, with the letter of the day.
- iPad extra large: the medium layout, larger.
- Lock Screen, water only: a ring with the percentage; a rectangle with the amount, the next glass and a progress bar; an inline line "Agua 1.250 ml".
- Control (Control Center / Action button): "Añadir 250 ml", with today's total.

FINISH
- It changes by itself at the time of each glass, at 11:00 and 21:00, at the end of the fast and at midnight. No internet needed.

CHECK IT WITH THESE VALUES
- 0 ml at 07:00, no fast: empty siphon, Faltan 4.000 ml, Próximo vaso 08:00, Toca ayunar
- 1,250 ml at 14:00, no fast: Faltan 2.750 ml, Próximo vaso 14:15, Puedes comer
- 4,000 ml at 18:00: full siphon, Meta cumplida, Mañana, 08:00
- "Empezar" at 21:40: a countdown from 14:00:00, Libre a las 11:40
- The same fast at 11:45 the next day: Ya puedes comer
```

## How it turned out

- The goal, the 75 minutes, the 08:00 to 22:00 window, the 14 hours of the fast
  and the eating hours are fixed in the code: these widgets have no settings.
  They are changed by asking Claude, and the title and the end time follow.
- For real alerts, use the Clock or Reminders app.
- Times follow the iPhone's 12 or 24 hour setting.
- The prompt above was written from the published widget, so both agree.
