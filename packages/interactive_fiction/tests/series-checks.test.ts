import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import type { SceneFile } from "../src/engine/scenes.ts";
import { parseTwee } from "../src/engine/source.ts";
import { checkChapter } from "../scripts/series-checks.ts";
import { publishedPictures, resourceFolders, servedGame, type ChapterEntry, type Series } from "../scripts/series.ts";

test("everything wrong in a chapter is listed at once", () => {
  const story = parseTwee(':: StoryTitle\nT\n\n:: StoryData\n{"start": "A", "format": "Harlowe"}\n\n:: A\n(nosuchmacro: 1)\n[[Go|Nowhere]]');
  const series: Series = { id: "s", dir: "/s", sourceDir: "/s", manifest: { title: "S", chapters: [{ id: "01", source: "a", scenes: "01.json" }] }, stories: [story], settings: [{}], game: {} };
  const scenes: SceneFile = { scenes: { hall: { image: "hall.jpg", aspect: [16, 9], hotspots: [] } }, passages: { A: "hall" } };
  const { problems } = checkChapter(series, 0, scenes, () => false);
  expect(problems).toHaveLength(3);
  expect(problems.join("\n")).toMatch(/nosuchmacro[^]*Nowhere[^]*hall\.jpg/);
  expect(checkChapter(series, 0, null, () => false).problems).toContain("s/01 [scenes] 01.json not found.");
});

/** Two chapters showing the same picture, which is in the folder `two/resources` only. */
function withPicture(first: Partial<ChapterEntry>, second: Partial<ChapterEntry>): Series {
  const dir = mkdtempSync(join(tmpdir(), "series-"));
  mkdirSync(join(dir, "two/resources/images"), { recursive: true });
  writeFileSync(join(dir, "two/resources/images/map.jpg"), "");
  const story = parseTwee(':: StoryTitle\nT\n\n:: StoryData\n{"start": "A", "format": "Harlowe"}\n\n:: A\nA map.<img src="resources/images/map.jpg"><a href="https://example.com/x.jpg">x</a>');
  const chapters = [{ id: "01", source: "a", ...first }, { id: "02", source: "b", ...second }];
  return { id: "s", dir, sourceDir: dir, manifest: { title: "S", chapters }, stories: [story, story], settings: [{}, {}], game: {} };
}
const missing = (series: Series, i: number) => checkChapter(series, i, null, () => false).problems;

test("a picture the text shows and no served folder has is a problem, with its passage", () => {
  const series = withPicture({}, {});
  expect(missing(series, 0)).toHaveLength(1);
  expect(missing(series, 0)[0]).toMatch(/s\/01 \[A\] uses resources\/images\/map\.jpg/);
  expect(checkChapter(series, 0, null, (path) => path === "resources/images/map.jpg").problems).toEqual([]);
  expect(missing(withPicture({}, { resources: "two/resources" }), 0)).toEqual([]);
});

test("a draft's own pictures are found for it, and neither served nor counted for a published chapter", () => {
  const series = withPicture({}, { resources: "two/resources", draft: true });
  expect(missing(series, 1)).toEqual([]);
  expect(missing(series, 0)).toHaveLength(1);
  expect(resourceFolders(series, false)).toEqual([]);
  expect(resourceFolders(series, true)).toEqual([join(series.dir, "two/resources")]);
});

test("a draft's scene pictures, rooms, documents and stings stay out of the public build, and what a published chapter also uses stays in", () => {
  const story = parseTwee(':: StoryTitle\nT\n\n:: StoryData\n{"start": "A", "format": "Harlowe"}\n\n:: A\nText.');
  const scene = (name: string) => ({ image: `scenes/${name}.jpg`, aspect: [16, 9] as [number, number], room: name, hotspots: [] });
  const scenes: SceneFile[] = [
    { scenes: { hall: scene("hall") }, passages: { A: "hall" } },
    { scenes: { hall: scene("hall"), attic: scene("attic"), cover: scene("cover") }, passages: { A: "attic" } },
  ];
  const series: Series = {
    id: "s",
    dir: "/s",
    sourceDir: "/s",
    manifest: { title: "S", chapters: [{ id: "01", source: "a" }, { id: "02", source: "b", draft: true }] },
    stories: [story, story],
    settings: [{}, {}],
    game: {
      title: { image: "scenes/cover.jpg" },
      audio: { rooms: { hall: "hum", attic: "drip", spare: "hum" }, stings: [{ chapter: "01", passage: "A" }, { chapter: "02", passage: "A" }] },
      documents: [{ chapter: "02", passage: "A", title: "Diary" }],
      inventory: { variable: "items", items: { key: { quote: { chapter: "01", passage: "A", text: "Text." } }, saw: { quote: { chapter: "02", passage: "A", text: "Text." } } } },
    },
  };
  const pictures = ["scenes/hall.jpg", "scenes/attic.jpg", "scenes/cover.jpg", "scenes/nobody.jpg", "resources/map.jpg"];
  expect(pictures.filter(publishedPictures(series, scenes, false))).toEqual(["scenes/hall.jpg", "scenes/cover.jpg", "resources/map.jpg"]);
  expect(servedGame(series, scenes, false)).toEqual({
    title: { image: "scenes/cover.jpg" },
    audio: { rooms: { hall: "hum", spare: "hum" }, stings: [{ chapter: "01", passage: "A" }] },
    documents: [],
    inventory: { variable: "items", items: { key: { quote: { chapter: "01", passage: "A", text: "Text." } } } },
  });
  expect(pictures.filter(publishedPictures(series, scenes, true))).toContain("scenes/attic.jpg");
  expect(servedGame(series, scenes, true)).toEqual(series.game);
});
