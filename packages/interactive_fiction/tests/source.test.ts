import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { parseStory, parseTwee, parseTwineHtml, withSettings } from "../src/engine/source.ts";

const mini = readFileSync(new URL("./fixtures/mini.twee", import.meta.url), "utf8");

describe("Twee 3", () => {
  test("reads title, start, tags and the stylesheet, and drops the special passages", () => {
    const story = parseTwee(mini);
    expect(story.title).toBe("Mini");
    expect(story.start).toBe("Start");
    expect(story.passages.map((p) => p.name)).not.toContain("StoryData");
    expect(story.passages.find((p) => p.name === "Setup")?.tags).toEqual(["startup"]);
    expect(story.stylesheet).toContain('tags~="scene"');
  });

  test("a script passage is left out and named, so the build can say the reader does not run it", () => {
    const story = parseTwee(":: Script [script]\nalert(1)\n\n:: Empty [script]\n\n:: Start\nHi");
    expect(story.passages.map((p) => p.name)).toEqual(["Start"]);
    expect(story.scripts).toEqual(["Script"]);
    expect(parseTwee(":: Start\nHi").scripts).toBeUndefined();
  });
});

describe("published Twine HTML", () => {
  const html = `<tw-storydata name="T &amp; U" startnode="2" format="Harlowe" format-version="3.3.9">
<style role="stylesheet" id="twine-user-stylesheet" type="text/twine-css">.x{}</style>
<script role="script" id="twine-user-script" type="text/twine-javascript"></script>
<tw-passagedata pid="1" name="A" tags="t1 t2">(if: $x &lt; 2)[&quot;hi&quot;]</tw-passagedata>
<tw-passagedata pid="2" name="B" tags="">[[A]]</tw-passagedata></tw-storydata>`;

  test("unescapes passages and finds the start by pid", () => {
    const story = parseTwineHtml(html);
    expect(story.title).toBe("T & U");
    expect(story.start).toBe("B");
    expect(story.passages[0]).toEqual({ name: "A", tags: ["t1", "t2"], text: '(if: $x < 2)["hi"]' });
    expect(story.stylesheet).toBe(".x{}");
  });

  test("a published build that carries JavaScript is refused rather than run without it", () => {
    expect(() => parseTwineHtml(html.replace("</script>", "alert(1)</script>"))).toThrow(/JavaScript/);
  });

  test("parseStory tells the two formats apart", () => {
    expect(parseStory(html).start).toBe("B");
    expect(parseStory(mini).start).toBe("Start");
  });
});

describe("a chapter's settings", () => {
  const start = (name: string) => `:: StoryData\n{"start": "${name}"}\n\n`;
  const notice = ":: Notice\nBefore you read.\n[[Go on|First]]\n\n";
  const chapter = ":: First\nThe first screen.\n[[Next]]\n\n:: Next\nThe end.";
  const settings = { start: "First", skip: ["Notice"] };

  test("a skipped passage is left out and the chapter opens on its own start, whatever the sources hold", () => {
    const listed = withSettings(parseTwee(start("Notice") + notice + chapter), settings);
    const named = withSettings(parseTwee(start("Notice") + chapter), settings);
    const neither = withSettings(parseTwee(start("First") + chapter), settings);
    for (const story of [listed, named, neither]) {
      expect(story.start).toBe("First");
      expect(story.passages.map((p) => p.name)).toEqual(["First", "Next"]);
    }
  });

  test("a chapter with no settings is the story as written, the passage included", () => {
    const story = parseTwee(start("Notice") + notice + chapter);
    expect(withSettings(story, {})).toBe(story);
    expect(withSettings(story, {}).passages.map((p) => p.name)).toContain("Notice");
  });

  test("a chapter that would open on a passage it skips is refused", () => {
    expect(() => withSettings(parseTwee(start("Notice") + notice + chapter), { skip: ["Notice"] })).toThrow(/opens on "Notice", which it skips/);
  });
});
