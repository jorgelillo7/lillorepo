import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import type { SceneFile } from "../src/engine/scenes.ts";
import { parseTwee } from "../src/engine/source.ts";
import { checkChapter } from "../scripts/series-checks.ts";
import { resourceFolders, type ChapterEntry, type Series } from "../scripts/series.ts";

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
