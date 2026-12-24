"""The Gemini prompts behind the web and bot icons, and the command that redraws a master.

Each master is the icon's subject alone, keyed out to transparency, in `masters/<name>.png`
(with the `.prompt.txt` the drawing script writes beside it). `scripts/generate_web_icons.py`
puts it on its background and cuts every size the apps serve.

  python3 scripts/web_icons/prompts.py <name>     redraw one master (billed per image)
  python3 scripts/web_icons/prompts.py            list the names

Each `.prompt.txt` records the exact prompt, model and aspect that drew its master; a master
drawn before a later edit of STYLE keeps its own record.

Drawing goes through lillo-android-apps `scripts/gemini_image.py` (cloned beside this repo),
which reads the paid Gemini key into memory from Secret Manager and never writes it anywhere.
Look at every new master large before cutting sizes: stray text, a frame or tile drawn
behind the subject, extra objects.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
GEMINI = Path.home() / "Projects" / "lillo-android-apps" / "scripts" / "gemini_image.py"
GEMINI_PYTHON = (
    Path.home() / "Projects" / "lillo-android-apps" / ".venv" / "bin" / "python"
)

STYLE = (
    "A single glossy 3D-cartoon object for a mobile app icon, in the polished style of top casual "
    "mobile games: chunky rounded proportions, bold saturated flat colours with soft shading, a "
    "crisp glossy highlight on the upper left, a thick dark outline around the whole silhouette, "
    "front three-quarter view, centred, filling most of the frame with a small margin. "
    "Only the object, floating alone: no background scene, no app-icon tile, no rounded square, no card, "
    "no frame, no letterbox bars, no circle behind it, no cast shadow, no glow, no text, no letters, no numbers, no logos, no brands, no people."
)

ICONS = {
    "be-water": {
        "prompt": "A big, chubby clear-blue plastic mineral-water bottle filling the frame, with a white cap and a plain "
        "white label showing one big blue water drop, slightly tilted, with a small splash of water "
        "and two round droplets jumping off its side.",
    },
    "biwenger-tools": {
        "prompt": "A shiny golden trophy cup with two round handles on a short dark-red base, and a "
        "classic round black-and-white football (soccer ball, pentagon pattern, perfectly round, "
        "not an oval rugby ball) resting in its mouth, two small sparkle stars beside it.",
    },
    "chucknorris-bot": {
        "prompt": "A tan leather cowboy boot with a silver spur, toe pointing up and to the right "
        "mid roundhouse kick, a white curved motion swoosh trailing behind the heel, kicking a "
        "white comic speech bubble with three dots that cracks apart at the toe with a small "
        "yellow impact burst. No leg, no person, only the boot.",
    },
    "interactive-fiction": {
        "prompt": "An open antique storybook seen slightly from above, a deep blue leather cover and "
        "thick cream pages, and standing on the open pages one old brass oil lantern, lit, its "
        "flame glowing warm gold and lighting the pages around it. Only the book and the lantern; "
        "the lantern is large and clear, about half the height of the whole picture. No frame, "
        "no tile, no rounded square and no shape of any kind behind the book.",
    },
    "wishlist": {
        "prompt": "A chunky cream-white gift box with a bright red ribbon crossing the lid and "
        "the sides, topped by a big glossy golden bow, the lid slightly lifted.",
    },
    "wishlist-admin-key": {
        "prompt": "A chunky golden old-fashioned key with a round ornate bow and two teeth, "
        "lying diagonally, bow at the top left. Same rendering, outline weight and gloss as the "
        "reference gift.",
        "ref": "wishlist",
    },
}


def draw(name: str) -> None:
    """Ask Gemini for one master and key its background out."""
    spec = ICONS[name]
    masters = HERE.relative_to(REPO) / "masters"
    command = [
        str(GEMINI_PYTHON),
        str(GEMINI),
        str(masters / f"{name}.png"),
        f"{spec['prompt']} {STYLE}",
        "--transparent",
        "--key",
        spec.get("key", "green"),
        "--aspect",
        "1:1",
    ]
    if "ref" in spec:
        command += ["--ref", str(masters / f"{spec['ref']}.png")]
    subprocess.run(command, check=True, cwd=REPO)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ICONS:
        draw(sys.argv[1])
    else:
        sys.exit(__doc__ + "\nNames: " + ", ".join(ICONS))
