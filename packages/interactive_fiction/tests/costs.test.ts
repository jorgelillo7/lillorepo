import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { report, select } from "../scripts/costs.ts";
import { chapter3Rows, historyRows, marbleRows, newRows, roomLedgerRows, unloggedRows } from "../scripts/costs-import.ts";
import { type BillLine, HISTORY_PROJECT, type MeterDay, NO_EXPORT, billQuery, findExport, meterDays, projectOf, reconcileBill, reconcileMeter } from "../scripts/costs-reconcile.ts";
import { GEMINI_PROJECT, type LedgerRow, appendRows, chapterOf, geminiKey, geminiRow, ledgerPath, pictureUsd, readLedger, readPrices, worldLabsRow } from "../scripts/ledger.ts";

const prices = readPrices();
const FLASH = "gemini-3.1-flash-image";
const here = new URL(".", import.meta.url).pathname;
const pkg = join(here, "..");

/** A Gemini answer's usage as the API returns it for one 2K picture. */
const usage = (prompt: number, text: number) => ({
  promptTokenCount: prompt,
  candidatesTokenCount: 1680 + text,
  candidatesTokensDetails: [{ modality: "IMAGE", tokenCount: 1680 }],
});
const context = { story: "samantha", chapter: "03", scene: "hall", tool: "view.ts" };
const call = (time: string, over: Partial<LedgerRow> = {}): LedgerRow => ({
  ...geminiRow(prices, FLASH, context, { usageMetadata: usage(528, 529), responseId: "r1" }, new Date(time)),
  ...over,
});
const temp = () => mkdtempSync(join(tmpdir(), "if-costs-"));

describe("a paid call's row", () => {
  test("a Gemini call is priced from the token counts of its answer and the price table", () => {
    const row = call("2026-12-03T10:48:37Z");
    expect(row).toMatchObject({
      time: "2026-12-03T10:48:37.000Z",
      story: "samantha",
      chapter: "03",
      scene: "hall",
      tool: "view.ts",
      provider: "google",
      model: FLASH,
      input: { tokens: 528 },
      output: { imageTokens: 1680, textTokens: 529, images: 1 },
      prices: { input: 0.5, outputText: 3, outputImage: 60 },
      basis: "measured",
      requestId: "r1",
    });
    expect(row.usd).toBeCloseTo((528 * 0.5 + 1680 * 60 + 529 * 3) / 1e6, 6);
  });

  test("an answer that was charged for no picture is still a row", () => {
    const row = geminiRow(prices, FLASH, context, { usageMetadata: { promptTokenCount: 400, candidatesTokenCount: 30 } });
    expect(row.output).toEqual({ imageTokens: 0, textTokens: 30, images: 0 });
    expect(row.usd).toBeCloseTo((400 * 0.5 + 30 * 3) / 1e6, 6);
  });

  test("a World Labs world is priced from the credits its operation reports", () => {
    const row = worldLabsRow(prices, "marble-1.1", { ...context, tool: "generate.ts" }, { credits: 1580, pictures: 1, operationId: "op-1" });
    expect(row).toMatchObject({ provider: "worldlabs", output: { credits: 1580 }, prices: { creditsPerUsd: 1250 }, usd: 1.264, basis: "measured", requestId: "op-1" });
  });

  test("a model with no price in the table is refused", () => {
    expect(() => geminiRow(prices, "gemini-unknown", context, {})).toThrow(/prices\.json/);
    expect(() => pictureUsd(prices, "marble-1.1")).toThrow(/prices\.json/);
  });

  test("every price in the table names its source and the day it was read", () => {
    for (const price of Object.values(prices)) {
      expect(price.source).toMatch(/^https:\/\//);
      expect(price.checked).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    }
  });

  test("the chapter of a scene is the one whose scene file has it, by id or by picture", () => {
    const series = temp();
    writeFileSync(join(series, "01-scenes.json"), JSON.stringify({ scenes: { room: { image: "scenes/room.jpg" } } }));
    writeFileSync(join(series, "02-scenes.json"), JSON.stringify({ scenes: { hall: { image: "scenes/hall-v2.jpg" } } }));
    expect(chapterOf(series, "room")).toBe("01");
    expect(chapterOf(series, "hall-v2")).toBe("02");
    expect(chapterOf(series, "yard")).toBeNull();
  });
});

describe("the ledger file", () => {
  test("rows are appended one JSON line each under costs/ in the worlds folder, and read back", () => {
    const dir = temp();
    const path = ledgerPath(dir);
    expect(path).toBe(join(dir, "costs", "ledger.jsonl"));
    appendRows([call("2026-12-03T10:00:00Z")], path);
    appendRows([call("2026-12-03T11:00:00Z", { scene: "patio" })], path);
    expect(readFileSync(path, "utf8").trim().split("\n")).toHaveLength(2);
    expect(readLedger(path).map((row) => row.scene)).toEqual(["hall", "patio"]);
  });

  test("without a worlds folder a tool is stopped before it pays", () => {
    expect(() => ledgerPath(null)).toThrow(/IF_WORLDS_DIR/);
  });

  test("the room builder's Python writes the same row as the TypeScript tools", () => {
    const dir = temp();
    const path = ledgerPath(dir);
    const script = [
      "import json, sys, pathlib",
      "import ledger",
      "row = ledger.gemini_row(sys.argv[2], json.loads(sys.argv[3]), story='samantha', chapter='03', scene='hall', project='lillo-historias', request_id='r1')",
      "ledger.append(ledger.path_in(pathlib.Path(sys.argv[1])), row)",
      "print(ledger.spent(ledger.path_in(pathlib.Path(sys.argv[1])), 'samantha', 'hall'))",
    ].join("\n");
    const spent = execFileSync("python3", ["-c", script, dir, FLASH, JSON.stringify(usage(528, 529))], { cwd: join(pkg, "tools/worlds/own"), encoding: "utf8" });
    const [python] = readLedger(path);
    const typescript = call(python.time, { tool: "room.py", project: GEMINI_PROJECT });
    expect(python).toEqual(typescript);
    expect(Number(spent)).toBeCloseTo(typescript.usd, 6);
  });

  test("every file that calls a paid API writes to the ledger", () => {
    const paid = /generativelanguage\.googleapis\.com|worlds:generate/;
    const files = ["scripts", "tools/worlds", "tools/worlds/own"].flatMap((folder) =>
      readdirSync(join(pkg, folder))
        .filter((name) => /\.(ts|py)$/.test(name))
        .map((name) => join(folder, name)),
    );
    const callers = files.filter((file) => paid.test(readFileSync(join(pkg, file), "utf8")) && !file.includes("costs"));
    expect(callers.sort()).toEqual(["scripts/art.ts", "tools/worlds/generate.ts", "tools/worlds/own/paint.py", "tools/worlds/view.ts"]);
    for (const file of callers) expect(readFileSync(join(pkg, file), "utf8"), file).toMatch(/appendRows\(|ledger\.append\(/);
  });
});

describe("npm run costs", () => {
  const rows: LedgerRow[] = [
    call("2026-11-08T12:00:00Z", { chapter: "01", basis: "estimated", calls: 3, usd: 0.3 }),
    call("2026-11-08T12:00:00Z", { chapter: "01", provider: "worldlabs", model: "marble-1.1", basis: "estimated", usd: 1.264 }),
    call("2026-12-03T10:00:00Z", { chapter: "03", usd: 0.1 }),
    call("2026-12-03T11:00:00Z", { chapter: "03", basis: "metered", usd: 0.11 }),
    call("2026-12-03T11:00:00Z", { story: "other", chapter: null, usd: 0.5 }),
  ];

  test("totals are by story, chapter and provider, with estimated rows apart from measured ones", () => {
    expect(report(rows).split("\n")).toEqual([
      "story     chapter  provider   calls  measured  metered  estimated  total US$",
      "other     —        google         1      0.50        —          —       0.50",
      "samantha  01       google         3         —        —       0.30       0.30",
      "samantha  01       worldlabs      1         —        —       1.26       1.26",
      "samantha  01       all            4         —        —       1.56       1.56",
      "samantha  03       google         2      0.10     0.11          —       0.21",
      "total                             7      0.60     0.11       1.56       2.27",
    ]);
  });

  test("--story, --chapter and --month narrow the rows", () => {
    expect(select(rows, { story: "samantha" })).toHaveLength(4);
    expect(select(rows, { chapter: "3" })).toHaveLength(2);
    expect(select(rows, { month: "2026-11" })).toHaveLength(2);
    expect(select(rows, { story: "samantha", month: "2026-12", chapter: "01" })).toEqual([]);
    expect(report([])).toMatch(/No paid call/);
  });
});

describe("reconciling with Google's meter", () => {
  const day = (model: string, date: string, requests: number, input: number, text: number, image = 1680 * requests): MeterDay => ({
    model,
    day: date,
    requests,
    input,
    outputImage: image,
    outputText: text,
  });
  const two = [call("2026-12-03T10:00:00Z"), call("2026-12-03T11:00:00Z")];

  test("a day whose calls, image tokens and cost are the meter's agrees", () => {
    const result = reconcileMeter(two, [day(FLASH, "2026-12-03", 2, 1056, 1058)], prices);
    expect(result.problems).toEqual([]);
    expect(result.lines).toHaveLength(1);
  });

  test("a call the ledger does not hold fails the day", () => {
    const result = reconcileMeter(two, [day(FLASH, "2026-12-03", 3, 1584, 1587)], prices);
    expect(result.problems).toHaveLength(1);
    expect(result.problems[0]).toMatch(/3360 image tokens in the ledger, 5040 on the meter/);
  });

  test("a call the meter does not have fails the day", () => {
    expect(reconcileMeter(two, [day(FLASH, "2026-12-03", 1, 528, 529)], prices).problems[0]).toMatch(/2 call\(s\), the meter 1 request/);
    expect(reconcileMeter(two, [], prices).problems[0]).toMatch(/Google's meter none/);
  });

  test("the same pictures at another cost fail the day", () => {
    const result = reconcileMeter(two, [day(FLASH, "2026-12-03", 2, 1056, 90_000)], prices);
    expect(result.problems[0]).toMatch(/on the meter at the table's prices/);
  });

  test("usage on days and models the ledger has nothing for is other users of the key, not a failure", () => {
    const meter = [day(FLASH, "2026-12-03", 2, 1056, 1058), day("gemini-3-pro-image", "2026-12-01", 56, 22718, 21378, 62720), day("gemini-3.6-flash", "2026-12-02", 4, 5656, 5063, 0)];
    const result = reconcileMeter(two, meter, prices);
    expect(result.problems).toEqual([]);
    expect(result.others).toEqual(["2026-12-01 gemini-3-pro-image: 56 request(s), US$7.83", "2026-12-02 gemini-3.6-flash: 4 request(s), no price in prices.json"]);
  });

  test("the meter's time series become one line per model and UTC day", () => {
    const point = (start: string, value: number) => ({ interval: { startTime: start }, value: { int64Value: String(value) } });
    const days = meterDays({
      requests: [{ metric: { labels: { model: FLASH } }, points: [point("2026-12-03T00:00:00Z", 39)] }],
      input: [
        { metric: { labels: { model: FLASH, limit_name: "GenerateContentPaidTierInputTokensPerModelPerMinute" } }, points: [point("2026-12-03T00:00:00Z", 27612)] },
        { metric: { labels: { model: FLASH, limit_name: "GenerateContentPaidTierInputTokensPerModelPerMinutePerUser" } }, points: [point("2026-12-03T00:00:00Z", 27612)] },
      ],
      output: [
        { metric: { labels: { model: FLASH, output_modality: "image" } }, points: [point("2026-12-03T00:00:00Z", 65520)] },
        { metric: { labels: { model: FLASH, output_modality: "text" } }, points: [point("2026-12-03T00:00:00Z", 18346), point("2026-12-02T00:00:00Z", 0)] },
        { metric: { labels: { model: FLASH } }, points: [] },
      ],
    });
    expect(days).toEqual([{ model: FLASH, day: "2026-12-03", requests: 39, input: 27612, outputImage: 65520, outputText: 18346 }]);
  });
});

describe("reconciling with the bill", () => {
  const rows = [call("2026-12-03T10:00:00Z", { usd: 4 })];
  const sku = "Gemini 3.1 Flash Image Image Output - Predictions";
  const line = (month: string, name: string, usd: number): BillLine => ({ project: HISTORY_PROJECT, month, sku: name, usd });

  test("a month billed what the ledger holds agrees, within the tolerance", () => {
    const result = reconcileBill(rows, [line("2026-12", sku, 3.9), line("2026-12", "generate content input token count gemini 3.1 flash image text", 0.06)], [], prices);
    expect(result.problems).toEqual([]);
    expect(result.lines).toEqual(["2026-12 gemini-3.1-flash-image: ledger US$4.00 + other users US$0.00 = US$4.00; billed US$3.96"]);
  });

  test("a month billed more than the ledger and the other users account for fails", () => {
    const result = reconcileBill(rows, [line("2026-12", sku, 5)], [], prices);
    expect(result.problems).toEqual(["2026-12 gemini-3.1-flash-image: US$4.00 accounted for, US$5.00 billed."]);
  });

  test("what the meter counted on days the ledger has nothing is other users' share of the bill", () => {
    const meter: MeterDay[] = [{ model: FLASH, day: "2026-12-10", requests: 10, input: 0, outputImage: 16800, outputText: 0 }];
    const result = reconcileBill(rows, [line("2026-12", sku, 5.01)], meter, prices);
    expect(result.problems).toEqual([]);
    expect(result.others).toEqual(["2026-12 gemini-3.1-flash-image: US$1.01 on the meter, on days the ledger has nothing"]);
  });

  test("a model the ledger has nothing for that month, and a SKU of no priced model, are other users and not a failure", () => {
    const bill = [line("2026-12", sku, 4), line("2026-12", "Generate_content image output token count for Gemini 3 Pro Image", 7.5), line("2026-12", "Gemini 3.6 Flash Text Output", 0.02)];
    const result = reconcileBill(rows, bill, [], prices);
    expect(result.problems).toEqual([]);
    expect(result.others).toEqual(["2026-12 Generate_content image output token count for Gemini 3 Pro Image: US$7.50 billed", "2026-12 Gemini 3.6 Flash Text Output: US$0.02 billed"]);
  });

  test("a month the ledger has nothing for is left alone, whatever was billed in it", () => {
    const result = reconcileBill(rows, [line("2026-12", sku, 4), line("2027-01", sku, 30)], [], prices);
    expect(result.problems).toEqual([]);
    expect(result.others).toEqual([]);
    expect(result.lines).toHaveLength(1);
  });

  test("a month the export does not hold is said to be unreconciled, and is not a failure", () => {
    const result = reconcileBill([...rows, call("2026-11-08T10:00:00Z")], [line("2026-12", sku, 4)], [], prices);
    expect(result.problems).toEqual([]);
    expect(result.lines[0]).toMatch(/^2026-11 .* not reconciled/);
  });

  test("without an export the command says the bill was not checked and where the steps are", () => {
    expect(NO_EXPORT).toMatch(/NOT reconciled against the bill/);
    const heading = /"Costs" → "(.+?)"/.exec(NO_EXPORT)![1];
    const operations = readFileSync(join(pkg, "OPERATIONS.md"), "utf8");
    expect(operations).toMatch(/^## Costs$/m);
    expect(operations).toContain(`### ${heading}\n`);
  });

  test("the export's table comes from IF_BILLING_EXPORT, and only names reach the query", () => {
    expect(findExport({ IF_BILLING_EXPORT: "p.d.t" })).toBe("p.d.t");
    const query = billQuery("be-water-app.billing_export.gcp_billing_export_v1_X", [HISTORY_PROJECT, GEMINI_PROJECT]);
    expect(query).toMatch(/service\.description = 'Gemini API'/);
    expect(query).toContain(`project.id IN ('${HISTORY_PROJECT}', '${GEMINI_PROJECT}')`);
    expect(() => billQuery("p.d.t` WHERE 1=1 --", [GEMINI_PROJECT])).toThrow(/not a table/);
    expect(() => billQuery("p.d.t", ["x' OR '1'='1"])).toThrow(/not a Google Cloud project/);
  });
});

describe("the key and the project it bills to", () => {
  test("the key is the package's own from the Keychain, billed to its own project", () => {
    expect(geminiKey({}, () => "keychain-key")).toEqual({ key: "keychain-key", project: GEMINI_PROJECT });
  });

  test("GEMINI_API_KEY is used instead when it names its project, and refused when it does not", () => {
    expect(geminiKey({ GEMINI_API_KEY: "other", GEMINI_PROJECT: "some-project" }, () => "keychain-key")).toEqual({ key: "other", project: "some-project" });
    expect(() => geminiKey({ GEMINI_API_KEY: "other" }, () => "keychain-key")).toThrow(/GEMINI_PROJECT/);
  });

  test("with no key anywhere the tool stops, and no error carries a key", () => {
    expect(() => geminiKey({}, () => "")).toThrow(/No Gemini key/);
    try {
      geminiKey({ GEMINI_API_KEY: "secret-value" }, () => "");
    } catch (error) {
      expect(String(error)).not.toContain("secret-value");
    }
  });

  test("no paid tool reads the key by itself or prints it", () => {
    for (const file of ["scripts/art.ts", "tools/worlds/view.ts", "tools/worlds/own/paint.py", "tools/worlds/own/room.py"]) {
      const source = readFileSync(join(pkg, file), "utf8");
      expect(source, file).not.toMatch(/env\.GEMINI_API_KEY|environ.*GEMINI_API_KEY/);
      expect(source, file).not.toMatch(/(console\.\w+|print)\([^)]*\bkey\b/);
    }
  });

  test("a row carries its project, and each project's rows are reconciled against that project", () => {
    const old = call("2026-12-03T10:00:00Z");
    const own = geminiRow(prices, FLASH, { ...context, project: GEMINI_PROJECT }, { usageMetadata: usage(528, 529) }, new Date("2026-12-04T10:00:00Z"));
    expect(own.project).toBe(GEMINI_PROJECT);
    expect([old, own].map(projectOf)).toEqual([HISTORY_PROJECT, GEMINI_PROJECT]);
  });
});

describe("importing the history", () => {
  const worlds = () => {
    const dir = temp();
    const series = temp();
    writeFileSync(join(series, "01-scenes.json"), JSON.stringify({ scenes: { habitacion: {}, fin: {} } }));
    writeFileSync(join(series, "02-scenes.json"), JSON.stringify({ scenes: { planta1: {}, "pasillo-p3": {}, "pasillo-p3-enfermera": {} } }));
    mkdirSync(join(dir, "own-worlds/habitacion/views"), { recursive: true });
    const old = (label: string, prompt: number, text: number) => JSON.stringify({ call: label, model: FLASH, usd: 0.12, seconds: 16, image: true, usage: usage(prompt, text) });
    writeFileSync(join(dir, "own-worlds/habitacion/views/ledger.jsonl"), `${old("widen wide", 528, 529)}\n${old("widen up", 480, 320)}\n`);
    mkdirSync(join(dir, "chapter3-art"));
    writeFileSync(
      join(dir, "chapter3-art/ledger.csv"),
      ["time,room,file,model,references,usd,result,size,sha256,prompt_sha256", `2026-12-03T11:48:37,hall,ch3-hall-a.jpg,${FLASH},a.jpg;b.png,0.12,ok,2752x1536,aa,bb`, `2026-12-03T11:49:27,patio,ch3-patio-a.jpg,${FLASH},a.jpg,0.12,ok,2752x1536,cc,dd`, ""].join("\n"),
    );
    mkdirSync(join(dir, "marble-worlds"));
    writeFileSync(
      join(dir, "marble-worlds/worlds.json"),
      JSON.stringify({ habitacion: { world: "w1", model: "marble-1.1" }, planta1: { world: "w2", model: "marble-1.1" }, "pasillo-p3": { world: "w3" }, "pasillo-p3-enfermera": { world: "w3" } }),
    );
    return { dir, series };
  };

  test("a room's own ledger becomes measured rows of its chapter, priced from its token counts", () => {
    const { dir, series } = worlds();
    const rows = roomLedgerRows(dir, series, prices);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toMatchObject({ story: "samantha", chapter: "01", scene: "habitacion", tool: "room.py", project: HISTORY_PROJECT, basis: "measured", input: { tokens: 528 }, output: { imageTokens: 1680, textTokens: 529 } });
    expect(rows[0].usd).toBeCloseTo(0.102651, 6);
    expect(rows[0].usd).not.toBe(0.12);
    expect(rows.map((row) => row.source)).toEqual(["own-worlds/habitacion/views/ledger.jsonl#1", "own-worlds/habitacion/views/ledger.jsonl#2"]);
  });

  test("chapter 3's pictures share what the meter counted that day beyond the calls with their own counts", () => {
    const { dir, series } = worlds();
    const counted = roomLedgerRows(dir, series, prices).map((row) => ({ ...row, time: "2026-12-03T11:11:00.000Z" }));
    const meter: MeterDay[] = [{ model: FLASH, day: "2026-12-03", requests: 4, input: 528 + 480 + 1601, outputImage: 4 * 1680, outputText: 529 + 320 + 900 }];
    const rows = chapter3Rows(dir, prices, meter, counted);
    expect(rows.map((row) => [row.chapter, row.scene, row.basis, row.input.tokens, row.output.imageTokens, row.output.textTokens])).toEqual([
      ["03", "hall", "metered", 801, 1680, 450],
      ["03", "patio", "metered", 800, 1680, 450],
    ]);
    expect(rows[0].time).toBe(new Date("2026-12-03T11:48:37").toISOString());
    expect(reconcileMeter([...counted, ...rows], meter, prices).problems).toEqual([]);
  });

  test("without the meter's day, chapter 3's pictures are estimated at the picture's price", () => {
    const { dir } = worlds();
    const rows = chapter3Rows(dir, prices, [], []);
    expect(rows.map((row) => [row.basis, row.usd])).toEqual([
      ["estimated", 0.1008],
      ["estimated", 0.1008],
    ]);
  });

  test("the Gemini calls nothing logged are estimated rows carrying the meter's tokens for their day", () => {
    const meter: MeterDay[] = [{ model: FLASH, day: "2026-11-03", requests: 21, input: 9841, outputImage: 35280, outputText: 7811 }];
    const rows = unloggedRows(prices, meter).filter((row) => row.time.startsWith("2026-11-03") && row.model === FLASH);
    expect(rows.map((row) => [row.chapter, row.calls, row.basis, row.output.imageTokens])).toEqual([
      ["01", 3, "estimated", 5040],
      ["02", 18, "estimated", 30240],
    ]);
    expect(rows.reduce((sum, row) => sum + row.input.tokens!, 0)).toBe(9841);
    expect(reconcileMeter(rows, meter, prices).problems).toEqual([]);
  });

  test("the World Labs worlds are estimated rows, one per world kept, plus chapter 1's discarded ones", () => {
    const { dir, series } = worlds();
    const rows = marbleRows(dir, series, prices);
    expect(rows.map((row) => [row.chapter, row.scene, row.usd, row.basis, row.provider])).toEqual([
      ["01", "habitacion", 1.264, "estimated", "worldlabs"],
      ["02", "planta1", 1.264, "estimated", "worldlabs"],
      ["02", "pasillo-p3", 1.264, "estimated", "worldlabs"],
      ["01", null, 6.5, "estimated", "worldlabs"],
    ]);
  });

  test("importing twice adds nothing", () => {
    const { dir, series } = worlds();
    const first = historyRows(dir, series, prices, []);
    expect(first.length).toBeGreaterThan(8);
    expect(new Set(first.map((row) => row.source)).size).toBe(first.length);
    expect(newRows(first, historyRows(dir, series, prices, [], first))).toEqual([]);
  });
});
