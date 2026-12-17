import { expect, test } from "vitest";
import type { SceneFile } from "../src/engine/scenes.ts";
import { parseTwee } from "../src/engine/source.ts";
import { checkChapter } from "../scripts/series-checks.ts";
import type { Series } from "../scripts/series.ts";

test("everything wrong in a chapter is listed at once", () => {
  const story = parseTwee(':: StoryTitle\nT\n\n:: StoryData\n{"start": "A", "format": "Harlowe"}\n\n:: A\n(nosuchmacro: 1)\n[[Go|Nowhere]]');
  const series: Series = { id: "s", dir: "/s", sourceDir: "/s", manifest: { title: "S", chapters: [{ id: "01", source: "a", scenes: "01.json" }] }, stories: [story], settings: [{}], game: {} };
  const scenes: SceneFile = { scenes: { hall: { image: "hall.jpg", aspect: [16, 9], hotspots: [] } }, passages: { A: "hall" } };
  const { problems } = checkChapter(series, 0, scenes, () => false);
  expect(problems).toHaveLength(3);
  expect(problems.join("\n")).toMatch(/nosuchmacro[^]*Nowhere[^]*hall\.jpg/);
  expect(checkChapter(series, 0, null, () => false).problems).toContain("s/01 [scenes] 01.json not found.");
});
