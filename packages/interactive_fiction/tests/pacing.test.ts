// @vitest-environment happy-dom
import { expect, test } from "vitest";
import { segment, tidyBreaks } from "../src/app/pacing.ts";

function passage(html: string): HTMLElement {
  const el = document.createElement("tw-passage");
  el.innerHTML = html;
  return el;
}

const long = (word: string) => `${word} `.repeat(Math.ceil(320 / (word.length + 1))).trim();

test("paragraphs split at line breaks, short lines are joined, and nothing is lost, in order", () => {
  const html = `${long("one")}<br>${long("two")}<br>Short.<br><br>Also short.<br>${long("three")}<br><div class="page">A <br><br> page</div><br>Tail.`;
  const p = passage(html);
  const segs = segment(p);
  expect(segs).toHaveLength(3);
  expect(segs[1].textContent).toBe(long("two"));
  // Short lines ride along with what follows; a short tail joins the last paragraph.
  expect(segs[2].textContent).toBe(`Short.Also short.${long("three")}A  pageTail.`);
  expect(p.textContent).toBe(passage(html).textContent);
  expect(p.innerHTML.replace(/<\/?tw-seg>/g, "")).toBe(passage(html).innerHTML);
});

test("a list of choices stays whole, with the text it follows", () => {
  const link = (label: string) => `<tw-link data-choice="${label}">${label}</tw-link><br>`;
  const doors = ["Go to the main door", "Go to the washrooms", "Go to the cafeteria", "Go to the library", "Climb the stairs", "Enter the office"];
  const segs = segment(passage(`${long("one")}<br>${long("two")}<br>${doors.map(link).join("")}`));
  expect(segs).toHaveLength(2);
  expect(segs[0].querySelector("tw-link")).toBeNull();
  expect([...segs[1].querySelectorAll("tw-link")].map((l) => l.textContent)).toEqual(doors);
  // The same when the story keeps the list in a named hook.
  const named = segment(passage(`${long("one")}<br>${long("two")}<br><tw-hook name="ways">${doors.map(link).join("")}</tw-hook><br>${long("three")}`));
  expect([...named[1].querySelectorAll("tw-link")].map((l) => l.textContent)).toEqual(doors);
});

test("the author's pages keep their paragraphs and blank lines, while the subtitles close their gaps", () => {
  const p = passage('One.<br><br>Two.<br>\n<br>Three.<div class="page"><br>\n<div><h3>Page 1</h3></div><br>First.<br>Second.<br><br>Third.<br></div>');
  tidyBreaks(p, ".page");
  expect(p.innerHTML).toBe('One.<br>Two.<br>\nThree.<div class="page">\n<div><h3>Page 1</h3></div>First.<br>Second.<br><br>Third.<br></div>');
});

test("a page laid out as a list gets no breaks between its items", () => {
  const p = passage('<div class="page"><br>\t<h3>Rules</h3><br> <ol><br> <li>One</li><br> <li>Two</li><br> </ol><br></div>');
  tidyBreaks(p, ".page");
  expect(p.querySelectorAll("br")).toHaveLength(0);
});

test("a passage read whole as a document keeps its blank lines", () => {
  const p = passage("One.<br><br>Two.");
  tidyBreaks(p, ".page", true);
  expect(p.innerHTML).toBe("One.<br><br>Two.");
});

test("an element is never split, even with blank lines inside it", () => {
  const segs = segment(passage('<div id="hud">a<br><br>b</div>'));
  expect(segs).toHaveLength(1);
  expect(segs[0].querySelector("#hud")?.textContent).toBe("ab");
});
