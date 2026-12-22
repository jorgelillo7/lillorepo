# iOS widgets made with Claude

Home Screen widgets for iPhone that the Claude app builds from a prompt. Each
one is a private artifact in the owner's Claude account; this folder keeps the
prompt that made it, its link and what the result can and cannot do.

| Widget | What it shows | Prompt and notes | Artifact |
|---|---|---|---|
| Agua y ayuno | Water drunk today against a 4,000 ml goal, in a siphon that fills, and a 14-hour fast with the time it ends | [`agua-y-ayuno.md`](agua-y-ayuno.md) | [open](https://claude.ai/artifact/1CYwWoLd77wCobrXj123nB) |
| Eventos Metropolitano | Whether the Metropolitano stadium has an event today or tomorrow | [`eventos-metropolitano.md`](eventos-metropolitano.md) | [open](https://claude.ai/artifact/46dYa1nM5PV4vW8Zm3EgFj) |
| ¿Ya es Navidad? | Days or nights until Christmas, with a bauble that fills | [`ya-es-navidad.md`](ya-es-navidad.md) | [open](https://claude.ai/artifact/REhspdrkSqm4TxK4piTqk5) |

The artifact links open only for their owner: the widgets are not shared.

## Put one on the Home Screen

Needs iOS 26.4 or later and a current Claude app.

1. Hold the Home Screen → Edit → Add Widget → Claude → "Widgets".
2. Hold the new widget → Edit Widget → choose it by name.

## Change one

Ask for the change in the Claude app, from the widget's artifact. Its code lives
in the artifact, not here. When the change alters what the prompt asks for,
update the widget's file in this folder.

## Make a new one

1. Paste the prompt in a new chat of the Claude app.
2. Add a file here with the prompt and how it turned out, and a row above.

What to know when writing the prompt:

- A widget cannot send notifications or ring. It can show the time of the next
  reminder.
- It has no settings screen: goals, hours and cities are fixed in its code.
- Data comes from public `https` addresses that need no key, or from one
  connector of the Claude account.
- Say what each size shows, the exact texts, the light and dark colours, and a
  few dates or values with the expected result.
