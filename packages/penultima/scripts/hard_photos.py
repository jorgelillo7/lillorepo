#!/usr/bin/env python3
"""Invented tickets photographed badly, read by the page's own reader in a browser.

Draws tickets in several layouts, spoils each photo as a phone in a bar does and tells
which were read right, which with a warning, which were not read and which are wrong
with nothing said, that make it fail. A seed takes a minute or two: not for CI.

  python3 scripts/hard_photos.py                       # on `npm run dev`
  python3 scripts/hard_photos.py --only curl,dim --seed 3 --out /tmp/photos

Needs Playwright: pip3 install playwright && python3 -m playwright install chromium
"""

import argparse
import base64
import collections
import random
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

NAMES = """CAÑA|DOBLE|TERCIO|VERMUT CASERO|VINO TINTO|RIOJA CRIANZA|COCA COLA
COCA COLA ZERO|FANTA LIMON|GIN TONIC|RON COLA|AGUA MINERAL|CAFE SOLO
CAFE CON LECHE|MAHOU 0,0|BRAVAS|TORTILLA|PAN|CLARA LIMON|MOSTO|ZUMO PIÑA
TINTO VERANO|CROQUETAS|CALAMARES|ENSALADILLA"""
LONG_NAMES = [
    "CROQUETAS CASERAS DE|SETAS",
    "TABLA DE QUESOS|VARIADOS",
    "HUEVOS ROTOS CON|JAMON",
]
LAYOUTS = ["columns", "amount", "last", "apart", "wrapped", "below", "long", "bare"]
WIDE = 40


def money(cents):
    return f"{cents // 100},{cents % 100:02d}"


def ticket_of(layout, luck):
    """The lines printed, what was sold as [how many, cents] and the total."""
    names = NAMES.replace("\n", "|").split("|")
    many = luck.randint(17, 21) if layout == "long" else luck.randint(3, 7)
    sold = []
    for name in luck.sample(names, many):
        n = 1 if layout == "bare" else luck.choice([1, 1, 2, 2, 3, 4, 5, 6])
        sold.append((n, name, luck.randint(12, 90) * 10 + luck.choice([0, 0, 5])))
    if layout == "wrapped":
        sold[1] = (2, luck.choice(LONG_NAMES), 950)
    out = ["BAR EL INVENTO".center(WIDE), "C/ FALSA 0 - NINGUNA".center(WIDE), ""]
    out += [f"MESA {luck.randint(1, 30)}   {'01/02/2030 21:14'}", "-" * WIDE]
    if layout in ("columns", "apart", "wrapped", "long"):
        out.append("UD  DESCRIPCION         PRECIO  IMPORTE")
    elif layout == "amount":
        out.append("CANT  PRODUCTO                 IMPORTE")
    elif layout == "last":
        out.append("CONCEPTO            UDS PRECIO  IMPORTE")
    for n, name, each in sold:
        first, *rest = name.split("|")
        amount = money(n * each)
        if layout == "amount":
            out.append(f"{n:>2}  {first:<25}{amount:>10}")
        elif layout == "last":
            out.append(f"{first:<20}{n:>3} {money(each):>6} {amount:>8}")
        elif layout == "bare":
            out.append(f"{first:<30}{amount:>9}")
        elif layout == "below":
            out += [first, f"   {n} x {money(each):<20}{amount:>12}"]
        else:
            out.append(f"{n:>2}  {first:<20}{money(each):>6} {amount:>8}")
        out += [f"    {more}" for more in rest]
    added = sum(n * each for n, _, each in sold)
    total = added
    out.append("-" * WIDE)
    if layout == "apart":
        tax = round(added * 0.1)
        total += tax
        out += [f"SUBTOTAL{money(added):>30}", f"IVA 10%{money(tax):>31}"]
    out += [f"TOTAL{money(total):>28} EUR", ""]
    if layout != "apart":
        base = round(total / 1.1)
        out.append(f"BASE {money(base)}   IVA 10%   {money(total - base)}")
    if luck.random() < 0.5:
        out.append(f"TARJETA{money(total):>31}")
    out += ["", "GRACIAS POR SU VISITA".center(WIDE)]
    return out, [[n, n * each] for n, _, each in sold], total


PLAIN = {"table": "#4a3528", "ink": 0.86, "tilt": 0.02, "light": 1.0}
WAYS = {
    "plain": {},
    "faded": {"ink": 0.36, "stripes": 1},
    "creased": {"creases": 3},
    "curled": {"curl": 0.045},
    "shadow": {"shadow": 0.5},
    "tilted": {"tilt": 0.13, "lean": 0.16},
    "dim": {"light": 0.42, "warm": 1, "noise": 16},
    "blurred": {"blur": 2.2},
    "finger": {"finger": 1},
    "white": {"table": "#e6e2da"},
    "small": {"far": 1},
    "awful": {
        "ink": 0.55,
        "curl": 0.03,
        "creases": 2,
        "shadow": 0.35,
        "light": 0.6,
        "warm": 1,
        "noise": 10,
        "blur": 1.1,
        "tilt": 0.06,
        "lean": 0.08,
    },
}

DRAW = """([lines, way, seed]) => {
  let state = seed + 1;
  const luck = () => {
    state = (state * 48271) % 2147483647;
    return state / 2147483647;
  };
  // The paper: a narrow font of dots, as a thermal printer's.
  const [wide, step] = [720, 38];
  const tall = lines.length * step + 90;
  const paper = document.createElement("canvas");
  [paper.width, paper.height] = [wide, tall];
  const pen = paper.getContext("2d", { willReadFrequently: true });
  pen.fillStyle = "#f3f1ec";
  pen.fillRect(0, 0, wide, tall);
  pen.fillStyle = `rgba(35,32,40,${way.ink})`;
  // One printer has a font of its own, the other a plain one, each letter in its cell.
  const plain = seed % 2 === 0;
  const [arial, mono] = ["Arial, 'Liberation Sans'", "Menlo, 'DejaVu Sans Mono'"];
  pen.font = plain ? `600 30px ${arial}, sans-serif` : `600 30px ${mono}, monospace`;
  const cell = plain ? 19 : pen.measureText("0").width;
  const squeeze = (wide - 56) / (40 * cell);
  lines.forEach((line, i) => {
    const big = line.startsWith("TOTAL") ? 1.12 : 1;
    pen.setTransform(squeeze, 0, 0, big, 28, 62 + i * step);
    [...line].forEach((letter, at) => {
      const spare = cell - Math.min(cell, pen.measureText(letter).width);
      pen.fillText(letter, at * cell + spare / 2, 0, cell);
    });
  });
  pen.setTransform(1, 0, 0, 1, 0, 0);
  // The heads that burn less: pale bands down the ticket.
  if (way.stripes)
    for (let i = 0; i < 5; i++) {
      pen.fillStyle = "rgba(243,241,236,0.45)";
      pen.fillRect(luck() * wide, 0, 8 + luck() * 30, tall);
    }
  const ink = pen.getImageData(0, 0, wide, tall).data;
  const [W, H] = [1500, 2000];
  const photo = document.createElement("canvas");
  [photo.width, photo.height] = [W, H];
  const out = photo.getContext("2d", { willReadFrequently: true });
  out.fillStyle = way.table;
  out.fillRect(0, 0, W, H);
  const image = out.getImageData(0, 0, W, H);
  const data = image.data;
  // Where the paper lies: turned a little, and farther at the top when it leans.
  const fit = Math.min((W * 0.8) / wide, (H * 0.88) / tall) * (way.far ? 0.62 : 1);
  const [cos, sin] = [Math.cos(way.tilt), Math.sin(way.tilt)];
  const place = (u, v) => {
    const near = 1 + (way.lean ?? 0) * (v - 0.5);
    const x = (u - 0.5) * wide * fit * near;
    const y = (v - 0.5) * tall * fit * (1 - (way.lean ?? 0) / 3);
    return [W / 2 + x * cos - y * sin, H / 2 + x * sin + y * cos];
  };
  const fold = () => [0.15 + luck() * 0.7, luck() * 0.5 - 0.25];
  const folds = Array.from({ length: way.creases ?? 0 }, fold);
  const [angle, cut] = [0.5 + luck() * 0.6, 0.35 + luck() * 0.3];
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      // Back from the photo to the paper.
      const [dx, dy] = [x - W / 2, y - H / 2];
      const [rx, ry] = [dx * cos + dy * sin, -dx * sin + dy * cos];
      const v0 = ry / (tall * fit * (1 - (way.lean ?? 0) / 3)) + 0.5;
      const u = rx / (wide * fit * (1 + (way.lean ?? 0) * (v0 - 0.5))) + 0.5;
      let v = v0 + (way.curl ?? 0) * Math.sin(u * Math.PI) * (wide / tall);
      const at = (y * W + x) * 4;
      let shade = way.light;
      const dark = x / W + (y / H) * angle - cut - 0.3;
      if (way.shadow) shade *= 1 - way.shadow / (1 + Math.exp(-dark * 60));
      let [r, g, b] = [data[at], data[at + 1], data[at + 2]];
      if (u >= 0 && u <= 1 && v >= 0 && v <= 1) {
        for (const [fold, slope] of folds) {
          const off = (v - fold - slope * (u - 0.5)) * tall;
          if (Math.abs(off) < 26) {
            v += (Math.sign(off) * (1 - Math.abs(off) / 26) * 3) / tall;
            shade *= 1 + (off < 0 ? -0.22 : 0.05) * (1 - Math.abs(off) / 26);
          }
        }
        if (way.curl) shade *= 0.78 + 0.22 * Math.sin(u * Math.PI);
        const px = Math.min(wide - 1.01, Math.max(0, u * (wide - 1)));
        const py = Math.min(tall - 1.01, Math.max(0, v * (tall - 1)));
        const [ix, iy] = [px | 0, py | 0];
        const [s, t] = [px - ix, py - iy];
        const dot = (iy * wide + ix) * 4;
        const row = (at) => ink[at] * (1 - s) + ink[at + 4] * s;
        const mix = (k) => row(dot + k) * (1 - t) + row(dot + wide * 4 + k) * t;
        [r, g, b] = [mix(0), mix(1), mix(2)];
      }
      if (way.warm) [r, g, b] = [r * 1.05, g * 0.86, b * 0.62];
      const grain = (luck() - 0.5) * 2 * (way.noise ?? 3);
      data[at] = r * shade + grain;
      data[at + 1] = g * shade + grain;
      data[at + 2] = b * shade + grain;
    }
  out.putImageData(image, 0, 0);
  if (way.finger) {
    const [x, y] = place(1, 1);
    out.fillStyle = "#c98f72";
    out.beginPath();
    out.ellipse(x + 40, y + 60, 120, 260, -0.7, 0, 7);
    out.fill();
  }
  if (way.blur) {
    const soft = document.createElement("canvas");
    [soft.width, soft.height] = [W, H];
    const brush = soft.getContext("2d");
    brush.filter = `blur(${way.blur}px)`;
    brush.drawImage(photo, 0, 0);
    out.drawImage(soft, 0, 0);
  }
  const within = (part) => Math.min(1, Math.max(0, part));
  const corners = [[0, 0], [1, 0], [1, 1], [0, 1]].map(([u, v]) => {
    const [x, y] = place(u, v);
    return [within(x / W), within(y / H)];
  });
  return [photo.toDataURL("image/jpeg", 0.86).split(",")[1], corners];
}"""

# As the page does it; whoever is asked for the corners is taken to put them well.
READ = """async ([file, corners]) => {
  const kit = await import("/photo.js");
  const { readTicket } = await import("/ticket.js");
  const bytes = Uint8Array.from(atob(file), (letter) => letter.charCodeAt(0));
  const canvas = await kit.openPhoto(new Blob([bytes], { type: "image/jpeg" }));
  const pen = canvas.getContext("2d");
  const grey = kit.greyOf(pen.getImageData(0, 0, canvas.width, canvas.height));
  const found = kit.findPaper(grey);
  const text = [];
  window.reader ??= kit.startReader(() => {});
  const spy = {
    async read(...what) {
      text.push(await window.reader.read(...what));
      return text.at(-1);
    },
  };
  const paper = found?.sure ? found : { corners };
  const ticket = await kit.readPhoto(
    spy, grey, paper.corners, readTicket, undefined, paper.bend,
  );
  return { ticket, asked: !found?.sure, text };
}"""


def judged(ticket, sold, total):
    if ticket is None:
        return "unread"
    doubtful = (
        ticket["total"] is None
        or ticket["other"] is not None
        or (ticket["off"] != 0 and not ticket["tax"])
        or any(item["doubt"] for item in ticket["items"])
    )
    items = sorted([item["n"], item["cents"] or 0] for item in ticket["items"])
    right = items == sorted(sold) and ticket["total"] == total
    if right:
        return "right, warned" if doubtful else "right"
    return "wrong, warned" if doubtful else "WRONG IN SILENCE"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost:8787")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--only", default="", help="ways of spoiling, or layouts")
    parser.add_argument("--channel", help="a browser that is installed, as chrome")
    parser.add_argument("--out", type=Path, help="keeps here the photos not read right")
    args = parser.parse_args()
    only = set(filter(None, args.only.split(",")))
    ways = {k: v for k, v in WAYS.items() if k in only or not only & set(WAYS)}
    layouts = [name for name in LAYOUTS if name in only or not only & set(LAYOUTS)]
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    count = collections.defaultdict(collections.Counter)
    silent = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel)
        page = browser.new_page()
        page.goto(args.site)
        for way, how in ways.items():
            for layout in layouts:
                luck = random.Random(f"{layout} {args.seed}")
                lines, sold, total = ticket_of(layout, luck)
                spoiled = [lines, {**PLAIN, **how}, args.seed * 97 + len(layout)]
                file, corners = page.evaluate(DRAW, spoiled)
                since = time.monotonic()
                got = page.evaluate(READ, [file, corners])
                verdict = judged(got["ticket"], sold, total)
                count[way][verdict] += 1
                count[way]["corners asked"] += got["asked"]
                silent += verdict == "WRONG IN SILENCE"
                took = time.monotonic() - since
                print(f"{way:9}{layout:9}{took:5.1f} s  {verdict}", flush=True)
                if args.out and verdict != "right":
                    name = args.out / f"{way}-{layout}-{args.seed}"
                    name.with_suffix(".jpg").write_bytes(base64.b64decode(file))
                    seen = "\n\n".join("\n".join(text) for text in got["text"])
                    printed = "\n".join(lines)
                    said = f"{verdict}\n{got['ticket']}\n\n{printed}\n\n{seen}\n"
                    name.with_suffix(".txt").write_text(said)
        browser.close()
    for way, verdicts in count.items():
        told = ", ".join(f"{n} {verdict}" for verdict, n in verdicts.items() if n)
        print(f"{way}: {told}")
    return silent > 0


if __name__ == "__main__":
    sys.exit(main())
