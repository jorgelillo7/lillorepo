# ¿Ya es Navidad? — iPhone Christmas countdown

The prompt that builds an iPhone widget for the Claude app in the style of the
Android app «¿Ya es Navidad?»: how long until Christmas, and a bauble that fills
as it gets closer. The app lives in
[`lillo-android-apps`](https://github.com/jorgelillo7/lillo-android-apps/tree/master/apps/christmas-countdown).

How to place or change it: [`README.md`](README.md).

**Artifact:** <https://claude.ai/artifact/REhspdrkSqm4TxK4piTqk5> (private to its owner)

## How it turned out

- The count, the colours, the switch, the Lock Screen views and the control
  follow the prompt.
- The small size has no switch: it shows days or nights as chosen in a larger
  size or with the control.
- The large size has room for four of the eight dates; the rest are on the
  list's second page. The extra large size shows all eight.
- Leap years are right in the widget and in the Android app: on 25 December 2027
  the widget says "Próxima en 366 días".

## Prompt

```text
Build a premium iPhone Home Screen widget called "¿Ya es Navidad?": a countdown to Christmas (25 December), in the style of my Android app "¿Ya es Navidad?". All widget text is in Spanish, exactly as written below.

THE IDEA
A flat, round Christmas bauble in berry red with a small gold cap and a hook. It fills from the bottom as Christmas gets closer: almost empty on 26 December, full on Christmas Day. The fill is the share of the days passed from last Christmas to the next one. No gloss, no shine, no snow texture behind the text.

THE COUNT (same logic as the app)
- "Noches": calendar days from today to 25 December.
- "Días": whole days left (nights minus 1).
- On 24 December, in Días mode, show the hours left until midnight, rounded up: "9 horas".
- On 25 December: "¡Feliz Navidad!" and the bauble full. From the 26th it counts towards next year.
- Singular/plural: "1 día", "1 noche", "1 hora".
- A switch "Días | Noches" like the app's: the selected one filled, the other with a thin outline. Remember the choice.

TEXT
- Label, semibold, accent colour: "Hasta Navidad" (on Christmas Day: "25 de diciembre")
- Hero, large bold rounded: "9 días" / "10 noches" / "9 horas" / "¡Feliz Navidad!"
- Line: the weekday and date of Christmas: "Viernes, 25 dic". On Christmas Day: "Próxima en N días", N counted with the calendar to the next 25 December: 365, or 366 when a 29 February falls in between.

COLOUR (from the app's theme)
Light, a snowy morning: vertical gradient #FFF7F0 → #FBF1EE → #EAF1F6. Text #2B1418, secondary #6B4F55, accent text #A3122B, selected button #B5162F with white text.
Dark, the wine-to-midnight sky: vertical gradient #4A0E1C → #2A1020 → #0B1426. Text #EEE3E2, secondary #D9C8C8, accent text #F5CF6E, selected button #FFC857 with #3A2A00 text.
Bauble: berry #E63946 into #9B1B30, gold cap #FFC857, the empty part in the text colour at 15%.

SIZES
- Small: the number very large with the bauble beside it, and under it "Días hasta Navidad" (or noches/horas). No switch.
- Medium: label, hero, date line and the Días | Noches switch on the left; the bauble on the right. No switch on Christmas Day.
- Large: the medium layout on top. Below, "Fechas de las fiestas": one row per date with name, short date and days left ("hoy", "mañana", "en 7 días"), soonest first, each moving to its next year once passed:
  Inmaculada 8 dic, Lotería 22 dic, Nochebuena 24 dic, Navidad 25 dic, Inocentes 28 dic, Nochevieja 31 dic, Año Nuevo 1 ene, Reyes 6 ene.
- Extra large: the same as large, with all eight dates in view.
- Lock Screen: a ring with the nights left; a rectangle with "Hasta Navidad", the count and a progress bar; an inline line "Navidad: 10 noches".
- Control (Control Center / Action button): "Ver noches" or "Ver días", with the current count; it switches between the two.

FINISH
- Changes by itself at midnight, and every hour on Christmas Eve. No internet needed.
- Generous margins, one alignment grid, few text sizes, strong contrast.
- Subtle animation when the number changes and when the bauble fills. No emoji, shadows or gloss.

CHECK IT WITH THESE DATES
- 16 Dec 2026: 8 días / 9 noches / Viernes, 25 dic
- 24 Dec 2026, 15:20: 9 horas / 1 noche
- 25 Dec 2026: ¡Feliz Navidad! / Próxima en 365 días, bauble full
- 26 Dec 2026: 363 días / 364 noches / Sábado, 25 dic, bauble almost empty
- 25 Dec 2027: ¡Feliz Navidad! / Próxima en 366 días
```
