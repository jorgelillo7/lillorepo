/**
 * A rendered passage split into the paragraphs it is read in. Only the passage's
 * top-level nodes are grouped, at line breaks; an element is never split, so
 * the author's own HTML (a diary page, his HUD, an input) always appears
 * whole. Nothing is removed: every node is moved, in order, into a segment,
 * and every segment is eventually shown.
 */

const isBr = (n: Node) => n.nodeType === Node.ELEMENT_NODE && (n as Element).tagName === "BR";
const isBlank = (n: Node) => n.nodeType === Node.TEXT_NODE && !n.textContent!.trim();

const BLOCKS = "h1, h2, h3, h4, h5, h6, ol, ul, li, div, p, table, hr";

/** The nearest sibling on one side that is more than the space or the comments of the source. */
function beside(n: Node, side: "previousSibling" | "nextSibling"): Node | null {
  let at = n[side];
  while (at && (isBlank(at) || at.nodeType === Node.COMMENT_NODE)) at = at[side];
  return at;
}

/**
 * Fit a passage's line breaks to where they are read. In the subtitles a blank line becomes a single
 * break: there is no room for gaps. A page of the author's own (`documents`, or the `whole` passage)
 * keeps its paragraphs and blank lines, less the breaks that only come from how its HTML is laid out
 * in the source: inside a list, or against a block that already starts and ends its own line.
 */
export function tidyBreaks(passage: HTMLElement, documents: string, whole = false): void {
  for (const br of [...passage.querySelectorAll("br")]) {
    if (whole || br.closest(documents)) {
      const isBlock = (n: Node | null) => n?.nodeType === Node.ELEMENT_NODE && (n as Element).matches(BLOCKS);
      if (br.parentElement?.matches("ol, ul") || isBlock(beside(br, "previousSibling")) || isBlock(beside(br, "nextSibling"))) br.remove();
      continue;
    }
    const before = beside(br, "previousSibling");
    if (before && isBr(before)) br.remove();
  }
}

/** Shorter paragraphs are joined with the next, so the reader is not asked to tap after every line. */
const MIN_CHARS = 300;

/** A line that holds only choices, in a named hook of the story or not. */
function isChoices(line: Node[]): boolean {
  const own = line.filter((n) => !isBr(n) && !isBlank(n));
  return own.length > 0 && own.every((n) => n.nodeType === Node.ELEMENT_NODE && ((n as Element).tagName === "TW-LINK" || ((n as Element).matches("tw-hook[name]") && isChoices([...n.childNodes]))));
}

/**
 * Group the passage's children into `<tw-seg>` blocks at line breaks, joining
 * short ones up to MIN_CHARS and a line of choices to what it follows, so a list of them is read
 * whole; returns the segments. The breaks stay inside the
 * segments, so the text lays out exactly as before.
 */
export function segment(passage: HTMLElement): HTMLElement[] {
  const nodes = [...passage.childNodes];
  const lines: Node[][] = [[]];
  for (let i = 0; i < nodes.length; i++) {
    lines[lines.length - 1].push(nodes[i]);
    if (isBr(nodes[i])) {
      // Keep a whole run of breaks (a blank line) with the line it ends.
      let j = i + 1;
      while (j < nodes.length && (isBr(nodes[j]) || isBlank(nodes[j]))) lines[lines.length - 1].push(nodes[j++]);
      i = j - 1;
      lines.push([]);
    }
  }
  const text = (group: Node[]) => group.map((n) => n.textContent ?? "").join("").trim();
  const groups: Node[][] = [];
  for (const line of lines) {
    if (!line.length) continue;
    const last = groups[groups.length - 1];
    if (last && (text(last).length < MIN_CHARS || !text(line) || isChoices(line))) last.push(...line);
    else groups.push([...line]);
  }
  // A short tail is joined to the paragraph before it.
  if (groups.length > 1 && text(groups[groups.length - 1]).length < MIN_CHARS / 3) {
    const tail = groups.pop()!;
    groups[groups.length - 1].push(...tail);
  }
  return groups.map((group) => {
    const seg = document.createElement("tw-seg");
    for (const n of group) seg.appendChild(n);
    passage.appendChild(seg);
    return seg;
  });
}
