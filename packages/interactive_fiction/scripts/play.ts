/**
 * Plays every built chapter end to end in a real (headless) Chrome, the way a
 * reader would: the explorer's shortest path to each ending of a published
 * chapter — every end code, or every ending passage — is played by its choice
 * labels, each choice made where a reader finds it: on its thing in the room,
 * else in the text, typing any code the chapter asks for — except the code the
 * previous chapter ends with, which the reader carries over: the passage that
 * asks for it must show, its field already filled. A draft is played
 * to its first ending only. The site is served with its own response headers
 * (scripts/serve.ts), so what the policy blocks fails here.
 *
 * Fails on a choice found nowhere, a hotspot with no place in its room, a fade
 * between rooms that never lifts, a path that does not reach its ending, a
 * title or panel that does not fit a small phone in landscape, a title screen covered
 * or not fitting on a phone held upright, any console
 * error, a build with nothing to play, and — where this Chrome can draw 3D —
 * a scene with a world that was shown as its picture.
 *
 *   npm run play          builds (drafts included, local only) and plays
 *   node scripts/play.ts  plays the dist/ already built (what `npm run verify` does)
 *
 * `--shots <dir>` saves a picture of each chapter's first room and of its ending.
 * `PLAY_ROOMS=preview` plays a build's preview rooms (`?rooms=preview`).
 * Needs Google Chrome; set CHROME_PATH if it is not in the usual place.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chapterFile, LIBRARY_FILE, worldsFile, type ChapterData, type SeriesEntry, type Served } from "../src/contract.ts";
import { sleep, withChrome, type Devtools } from "./chrome.ts";
import { exploreSeriesCached } from "./explore-cache.ts";
import { serve } from "./serve.ts";

const ROOT = new URL("../", import.meta.url).pathname;
const DIST = join(ROOT, "dist");
/** PLAY_PORT and PLAY_CDP_PORT move the two ports, for a second run beside this one. */
const WEB_PORT = Number(process.env.PLAY_PORT ?? 4179);
const CDP_PORT = Number(process.env.PLAY_CDP_PORT ?? 9399);
const BASE = `http://127.0.0.1:${WEB_PORT}/`;
/** PLAY_ROOMS=preview plays the rooms a build was given to try (IF_WORLDS_PREVIEW) in place of the series' own. */
const ROOMS = process.env.PLAY_ROOMS;
const ROOMS_QUERY = ROOMS ? `&rooms=${encodeURIComponent(ROOMS)}` : "";
const shotsAt = process.argv.indexOf("--shots");
const SHOTS = shotsAt > 0 ? process.argv[shotsAt + 1] : undefined;

const readDist = <T>(path: string) => JSON.parse(readFileSync(join(DIST, "stories", path), "utf8")) as T;

/** Wait until `expression` is true on the page, up to `ms`. */
async function until(c: Devtools, expression: string, ms = 20000): Promise<boolean> {
  for (let waited = 0; waited < ms; waited += 100) {
    if (await c.ev<boolean>(`!!(${expression})`)) return true;
    await sleep(100);
  }
  return false;
}

/** The passage is on screen and nothing is moving: no fade, and its text or a thing's choices showing. */
const SETTLED = `!document.getElementById('veil').classList.contains('on') && (!document.getElementById('subs').hidden || !document.getElementById('prompt').hidden || !document.getElementById('reopen').hidden)`;

async function shot(c: Devtools, name: string): Promise<void> {
  if (!SHOTS) return;
  mkdirSync(SHOTS, { recursive: true });
  const png = await c.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(SHOTS, `${name}.png`), Buffer.from(png.result!.data!, "base64"));
}

/**
 * Make one choice as a reader would: in the paragraph being read if it is there, else reading on to
 * the last paragraph and looking in the room. Returns where it was found, or "" when nowhere.
 */
async function choose(c: Devtools, step: string): Promise<string> {
  const label = JSON.stringify(step);
  const inText = `[...document.querySelectorAll('#subs-text tw-link[data-choice]')].find((l) => l.dataset.choice === ${label} && l.offsetParent !== null)`;
  for (let read = 0; read < 60; read++) {
    if (await c.ev<boolean>(`!document.getElementById('subs').hidden && !!(${inText})`)) return (await c.click(inText)) ? "text" : "";
    if (!(await c.ev<boolean>(`!document.getElementById('subs').hidden && !document.getElementById('subs-next').hidden`))) break;
    await c.ev(`document.getElementById('subs-next').click()`);
    await sleep(40);
  }
  // A thing in the room that holds the choice: touch it, then pick the choice among those it lists.
  const spot = `[...document.querySelectorAll('.spot')].find((s) => JSON.parse(s.dataset.choices).includes(${label}))`;
  if (!(await c.ev<boolean>(`!!(${spot})`))) return "";
  const name = await c.ev<string>(`(() => { const s = ${spot}; s.click(); return s.getAttribute('aria-label'); })()`);
  const offered = `[...document.querySelectorAll('#prompt-actions button')].find((b) => b.dataset.choice === ${label})`;
  if (!(await until(c, `!document.getElementById('prompt').hidden && ${offered}`, 3000))) return "";
  return (await c.click(offered)) ? `room: ${name}` : "";
}

/**
 * Play `path` through `chapter`. `carried` is the previous chapter's end code when the path starts by
 * giving it: the reader is left holding that code, as after finishing that chapter, and must offer it.
 */
async function playChapter(c: Devtools, series: SeriesEntry, chapter: string, path: string[], worlds: Served["worlds"], name: string, carried?: { from: string; code: string }): Promise<string | null> {
  // A fresh document at the chapter's own address, with no game saved for it.
  await c.send("Page.navigate", { url: `${BASE}?play=${Date.now()}${ROOMS_QUERY}` });
  await until(c, `document.getElementById('menu-chapters')`);
  const codes = JSON.stringify(carried ? { [carried.from]: carried.code } : {});
  await c.ev(`localStorage.removeItem('if:v1:${series.id}:${chapter}'); localStorage.setItem('if:v1:${series.id}:codes', ${JSON.stringify(codes)}); location.hash = '#/${series.id}/${chapter}'; true`);
  if (!(await until(c, `!document.getElementById('bar').hidden && ${SETTLED}`))) return "the chapter did not open";
  const can3d = await c.ev<boolean>(`document.documentElement.dataset.webgl2 === 'true'`);
  for (const [n, step] of path.entries()) {
    const typed = /^«(.*)»$/.exec(step);
    if (typed && carried && n === path.findIndex((p) => /^«.*»$/.test(p))) {
      const shown = await c.ev<string | null>(`document.querySelector('#subs-text input[data-bind]')?.value ?? null`);
      if (shown === null) return `the passage that asks for the code of chapter ${carried.from} was not shown`;
      if (shown !== carried.code) return `the code field holds «${shown}», not the carried code «${carried.code}»`;
      continue;
    }
    if (typed) {
      const ok = await c.ev<boolean>(`(() => { const i = document.querySelector('#subs-text input[data-bind]'); if (!i) return false;
        i.value = ${JSON.stringify(typed[1])}; i.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
      if (!ok) return `no code field for ${step}`;
      continue;
    }
    const where = await choose(c, step);
    if (!where) {
      const page = await c.ev<string>(`document.getElementById('subs-text').innerText.replace(/\\s+/g, ' ').slice(0, 160)`);
      const things = await c.ev<string>(`[...document.querySelectorAll('.spot')].map((s) => s.getAttribute('aria-label') + ' ' + s.dataset.choices).join(' | ')`);
      return `could not find «${step}» — in the room: ${things || "nothing"} — text: ${page}`;
    }
    await sleep(150);
    if (!(await until(c, SETTLED))) return `after «${step}» the fade to the next room never lifted`;
    const scene = await c.ev<string>(`document.getElementById('stage').dataset.scene`);
    const showing = await c.ev<string>(`document.getElementById('stage').dataset.showing`);
    if (can3d && worlds[scene] && showing !== "room") {
      const said = await c.ev<string>(`document.getElementById('notice').textContent`);
      return `after «${step}» the scene "${scene}" has a world and was shown as its picture${said ? ` («${said}»)` : ""}`;
    }
    await sleep(60);
    // A hotspot without a place in the room would sit unplaced in a corner, yet still take a click.
    const unplaced = await c.ev<string[]>(`[...document.querySelectorAll('.spot')].filter((s) => !s.style.left).map((s) => s.getAttribute('aria-label'))`);
    if (unplaced.length) return `after «${step}» no place in the room for: ${unplaced.join(", ")}`;
    if (n === 0) await shot(c, `${name}-first-room`);
  }
  for (let read = 0; read < 60 && (await c.ev<boolean>(`!document.getElementById('subs-next').hidden`)); read++) {
    await c.ev(`document.getElementById('subs-next').click()`);
    await sleep(40);
  }
  await shot(c, `${name}-ending`);
  const end = await c.ev<string>(`document.getElementById('subs-end').hidden ? '' : document.getElementById('subs-code').textContent`);
  if (!end || /no está escrito/.test(end)) return "the chapter did not reach its ending";
  const next = series.chapters[series.chapters.findIndex((ch) => ch.id === chapter) + 1];
  if (next && (await c.ev<boolean>(`document.getElementById('subs-next-chapter').hidden`))) return "the ending does not offer the next chapter";
  return null;
}

/** The title and the panels opened from it must fit the smallest phone held in landscape, with the browser's bars. */
async function checkSmallPhone(c: Devtools): Promise<string[]> {
  const problems: string[] = [];
  await c.send("Emulation.setDeviceMetricsOverride", { width: 750, height: 330, deviceScaleFactor: 1, mobile: true });
  await c.send("Page.navigate", { url: `${BASE}?small=${Date.now()}` });
  await until(c, `document.getElementById('menu-chapters')`);
  if (await c.ev<boolean>(`(() => { const e = document.getElementById('title'); return e.scrollHeight > e.clientHeight; })()`)) problems.push("the title screen does not fit 750×330");
  await c.ev(`document.getElementById('menu-chapters').click()`);
  if (!(await c.ev<boolean>(`!!document.querySelector('dialog.panel[open]')`))) problems.push("«Capítulos» does not open");
  else if (await c.ev<boolean>(`(() => { const e = document.querySelector('dialog.panel[open]'); return e.scrollHeight > e.clientHeight; })()`)) problems.push("«Capítulos» does not fit 750×330");
  await c.ev(`document.querySelector('dialog.panel[open]')?.close(); true`);
  await c.send("Emulation.setDeviceMetricsOverride", { width: 844, height: 390, deviceScaleFactor: 1, mobile: true });
  return problems;
}

/** Held upright, a phone shows the title screen whole, and asks to turn only once the title is gone. */
async function checkUprightPhone(c: Devtools): Promise<string[]> {
  const problems: string[] = [];
  const shown = `getComputedStyle(document.querySelector('.rotate')).display !== 'none'`;
  await c.send("Emulation.setDeviceMetricsOverride", { width: 390, height: 664, deviceScaleFactor: 1, mobile: true });
  await c.send("Page.navigate", { url: `${BASE}?upright=${Date.now()}` });
  await until(c, `document.getElementById('menu-chapters')`);
  if (await c.ev<boolean>(shown)) problems.push("held upright, the title screen is covered by the turn-your-phone screen");
  if (await c.ev<boolean>(`(() => { const e = document.getElementById('title'); return e.scrollHeight > e.clientHeight; })()`)) problems.push("the title screen does not fit 390×664");
  await c.ev(`document.getElementById('title').classList.add('gone'); true`);
  if (!(await c.ev<boolean>(shown))) problems.push("held upright past the title, nothing asks to turn the phone");
  await c.send("Emulation.setDeviceMetricsOverride", { width: 844, height: 390, deviceScaleFactor: 1, mobile: true });
  return problems;
}

async function main(): Promise<number> {
  const library = readDist<SeriesEntry[]>(LIBRARY_FILE);
  // Explored before anything is served: reading a long chapter's report would hold up the server a page is loading from.
  const explored = library.map((series) => {
    const data = series.chapters.map((ch) => readDist<ChapterData>(chapterFile(series.id, ch.id)));
    return { series, data, reports: exploreSeriesCached(data, series.carry ?? undefined, series.game.gameOver) };
  });
  const server = await serve(DIST, WEB_PORT);
  let failures = 0;
  let played = 0;
  try {
    await withChrome(
      CDP_PORT,
      async (c) => {
        await c.send("Page.enable");
        for (const problem of [...(await checkSmallPhone(c)), ...(await checkUprightPhone(c))]) {
          console.log(`✗ ${problem}`);
          failures++;
        }
        const can3d = await c.ev<boolean>(`document.documentElement.dataset.webgl2 === 'true'`);
        for (const { series, data, reports } of explored) {
          const { worlds } = readDist<Served>(worldsFile(series.id, ROOMS));
          const count = Object.keys(worlds).length;
          const how = !count ? "no rooms to show: played on its pictures and text" : can3d ? "played in 3D" : "this Chrome has no WebGL2: played on the still pictures";
          console.log(`· ${series.id}: ${count} worlds, ${how}`);
          for (const [i, ch] of series.chapters.entries()) {
            const d = data[i].discoveries;
            const report = reports[i];
            const endings = (ch.draft ? d?.endings.slice(0, 1) : d?.endings) ?? [];
            if (!endings.length) {
              console.log(`${ch.draft ? "·" : "✗"} ${series.id}/${ch.id}: no ending to play to`);
              if (!ch.draft) failures++;
              continue;
            }
            for (const [n, ending] of endings.entries()) {
              const path = d!.kind === "codes" ? (report.ownEndingPaths?.[ending] ?? report.endPaths[ending]) : report.deadEndPaths[ending];
              // The first code a path gives, when the previous chapter ends with it, is carried over instead of typed.
              const first = path?.map((p) => /^«(.*)»$/.exec(p)?.[1]).find((p) => p !== undefined);
              const carried = i > 0 && first !== undefined && first in reports[i - 1].endCodes ? { from: series.chapters[i - 1].id, code: first } : undefined;
              const before = c.errors.length;
              const problem = !path
                ? "the explorer found no path to it"
                : ((await playChapter(c, series, ch.id, path, worlds, `${series.id}-${ch.id}-${n + 1}`, carried)) ?? (c.errors.length > before ? `console: ${c.errors.slice(before).join(" / ")}` : null));
              console.log(`${problem ? "✗" : "✓"} ${series.id}/${ch.id} → ${ending}${path ? ` in ${path.length} choices` : ""}${problem ? ` — ${problem}` : ""}`);
              if (problem) failures++;
              else played++;
            }
          }
        }
      },
      // The splats do not draw without the GPU; a CI runner has none, and plays the still pictures.
      { gpu: !process.env.CI },
    );
  } finally {
    server.close();
    server.closeAllConnections();
  }
  if (!failures && !played) {
    console.error("✗ nothing was played: the build holds no chapter");
    return 1;
  }
  return failures ? 1 : 0;
}

process.exit(await main());
