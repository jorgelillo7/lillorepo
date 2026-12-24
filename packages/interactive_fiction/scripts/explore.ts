/**
 * Plays every path of every chapter and prints a report for the author:
 * unreachable passages, dead ends, end codes, runtime errors, and whether each
 * end code of a chapter is accepted by the next one.
 *
 *   node scripts/explore.ts [series] [--strict]
 *
 * With `--strict` it exits non-zero when a published chapter has something to fix before it ships
 * (`shipProblems`, or a code of the previous chapter it rejects), or when there is no chapter to
 * check at all. A draft is reported and never fails: it is unfinished by definition, and a draft
 * after the last published chapter is explored only with STORIES_DRAFTS=1. A passage another
 * chapter also has is shared code, listed apart when this chapter does not use it. A chapter too
 * large to explore exactly is covered instead (`src/engine/cover.ts`), and its report says what
 * is proved, what was found by a real path and what is only possible. The result is cached
 * (`explore-cache.ts`), each code as it ends.
 */

import { rejectedIn, sharedPassages, shipProblems } from "../src/engine/explore.ts";
import { exploreSeriesCached } from "./explore-cache.ts";
import { loadSeries, seriesIds } from "./series.ts";

function section(title: string, lines: string[]): void {
  if (lines.length) console.log(`  ${title}:\n${lines.map((l) => `    - ${l}`).join("\n")}`);
}

const args = process.argv.slice(2);
const strict = args.includes("--strict");
const only = args.find((a) => !a.startsWith("--"));
const failures: string[] = [];
let checked = 0;

for (const id of only ? [only] : seriesIds()) {
  const series = loadSeries(id);
  const carry = series.manifest.carry;
  console.log(`\n# ${series.manifest.title}`);
  const gameOver = series.game.gameOver;
  const drafts = process.env.STORIES_DRAFTS === "1";
  const count = Math.max(0, ...series.manifest.chapters.map((c, i) => (drafts || !c.draft ? i + 1 : 0)));
  const reports = exploreSeriesCached(series.stories, carry, gameOver, count);
  const shared = sharedPassages(series.stories);
  series.manifest.chapters.forEach((entry, i) => {
    const story = series.stories[i];
    const report = reports[i];
    if (!report) {
      console.log(`\n## ${entry.id} · ${story.title} (draft, not explored: STORIES_DRAFTS=1 to include it)`);
      return;
    }
    const previous = i > 0 ? Object.keys(reports[i - 1].endCodes) : [];
    console.log(`\n## ${entry.id} · ${story.title}${entry.draft ? " (draft)" : ""}`);
    console.log(`  ${report.states} states explored${report.truncated ? " — TRUNCATED, results incomplete" : ""}`);
    if (report.sampled) {
      console.log(`  Played in full with ${report.sampled.length} of ${previous.length} codes, a sample with every pair of values they carry in: ${report.sampled.join(", ")}`);
    }
    const proof = report.proof;
    if (proof) {
      console.log(`  Too large to explore exactly. Covered in ${proof.covered} states, with these left out of the state: ${proof.loose.join(", ")}`);
      console.log(
        report.truncated
          ? "  Nothing is proved: the covering run was cut off before it had played every state."
          : "  Proved, for each code played: no error page and no page with nothing to click and no code, but for what is listed below.",
      );
      console.log(`  Found by a real path: the ${report.visited.length} passages, the endings and the ${Object.keys(report.endCodes).length} end codes below. Possible only: ${proof.possibleCodes.length} more end codes.`);
      section("Found only in the covering run, which also plays states no reader may reach", proof.alarms.map((a) => `${a.kind} in ${a.passage} (${a.message}): ${a.path.join(" → ")}`));
      section("Passages the covering run reaches and no real path was found for", proof.coveredOnly);
      section("Passages the covering run ends in and no real path was found ending there", proof.endsOnly);
    }
    const expected = series.settings[i].unreached ?? [];
    section("Unreachable passages", report.unreached.filter((p) => !shared[i].has(p) && !expected.includes(p)));
    section("Not reached by exploring, on purpose (chapter-settings.json)", report.unreached.filter((p) => expected.includes(p)));
    section("Shared with another chapter and not used in this one", report.unreached.filter((p) => shared[i].has(p)));
    section(
      "Dead ends (nothing to click)",
      Object.entries(report.deadEnds).map(([p, n]) => `${p} (${n} ways in)`),
    );
    const endings = report.ownEndings ?? report.endCodes;
    const paths = report.ownEndingPaths ?? report.endPaths;
    section(
      `Endings, with the shortest way to each (${Object.keys(report.endCodes).length} end codes)`,
      Object.entries(endings).map(([e, n]) => `${e} (${n} ways): ${(paths[e] ?? []).join(" → ")}`),
    );
    section(
      "Runtime errors",
      Object.entries(report.errors).map(([p, m]) => `${p}: ${m}`),
    );

    const rejected = carry && previous.length ? rejectedIn(report, previous) : [];
    if (!entry.draft) {
      checked++;
      const problems = [...shipProblems(report, shared[i], expected), ...rejected.map((code) => `code ${code} from the previous chapter is treated like a wrong code`)];
      failures.push(...problems.map((p) => `${id}/${entry.id}: ${p}`));
    }
    if (carry && previous.length) {
      section(
        `Codes from chapter ${series.manifest.chapters[i - 1].id} treated like a wrong code`,
        rejected,
      );
      if (!rejected.length) console.log(`  Every code from chapter ${series.manifest.chapters[i - 1].id} is accepted.`);
      section(`Codes chapter ${series.manifest.chapters[i - 1].id} may give, with no real path found to them, treated like a wrong code (not a failure)`, report.refusedPossible ?? []);
    }
  });
}

if (strict) {
  if (!checked) failures.push("no published chapter to check");
  for (const f of failures) console.log(`✗ ${f}`);
  if (failures.length) {
    console.error(`\n${failures.length} thing(s) to fix before shipping.`);
    process.exit(1);
  }
  console.log(`\n✓ ${checked} published chapter(s): nothing to fix before shipping.`);
}
