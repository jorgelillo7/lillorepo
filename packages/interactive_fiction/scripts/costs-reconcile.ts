/**
 * The ledger's Gemini rows against what Google counted, for each Google Cloud
 * project a key billed to: the project's usage meter (Cloud Monitoring, per
 * model and UTC day), read with the owner's `gcloud` login. It changes
 * nothing and uses no service that can bill.
 *
 * A project may serve other users than this package, so the check is made
 * per model and day: usage on a day the ledger has nothing for that model is
 * reported as other users of the key and is not a failure.
 */

import { execFileSync } from "node:child_process";
import { geminiPrice, type LedgerRow, type Prices, type Tokens, tokensUsd } from "./ledger.ts";

/** The project of `be_water`'s paid key, which every Gemini row without a `project` was billed to. */
export const HISTORY_PROJECT = "gen-lang-client-0059905191";
/** A day's cost may differ from the meter's by this share or this many US$, whichever is more: rounding only. */
export const DAY_TOLERANCE = { share: 0.01, usd: 0.01 };

/** The Google Cloud project a Gemini row was billed to. */
export const projectOf = (row: LedgerRow) => row.project ?? HISTORY_PROJECT;

/** What Google's meter counted for one model on one UTC day. */
export interface MeterDay extends Tokens {
  model: string;
  day: string;
  requests: number;
}

interface Sum extends Tokens {
  calls: number;
  usd: number;
}

const within = (a: number, b: number, tolerance: { share: number; usd: number }) => Math.abs(a - b) <= Math.max(tolerance.usd, tolerance.share * Math.max(a, b));
const money = (usd: number) => `US$${usd.toFixed(2)}`;

/** The ledger's Gemini rows summed by `model|day` (UTC). */
export function ledgerSums(rows: LedgerRow[]): Map<string, Sum> {
  const sums = new Map<string, Sum>();
  for (const row of rows.filter((r) => r.provider === "google")) {
    const key = `${row.model}|${row.time.slice(0, 10)}`;
    const sum = sums.get(key) ?? { calls: 0, usd: 0, input: 0, outputImage: 0, outputText: 0 };
    sum.calls += row.calls ?? 1;
    sum.usd += row.usd;
    sum.input += row.input.tokens ?? 0;
    sum.outputImage += row.output.imageTokens ?? 0;
    sum.outputText += row.output.textTokens ?? 0;
    sums.set(key, sum);
  }
  return sums;
}

/** A meter day at the table's prices; null for a model the table does not price. */
export function meterUsd(prices: Prices, day: MeterDay): number | null {
  return prices[day.model]?.provider === "google" ? tokensUsd(geminiPrice(prices, day.model), day) : null;
}

export interface Reconciled {
  /** One line per thing compared. */
  lines: string[];
  /** What does not agree; empty when the ledger reconciles. */
  problems: string[];
  /** Usage of the key the ledger holds nothing for. */
  others: string[];
}

/** One project's rows against its meter, per model and UTC day. */
export function reconcileMeter(rows: LedgerRow[], meter: MeterDay[], prices: Prices): Reconciled {
  const result: Reconciled = { lines: [], problems: [], others: [] };
  const sums = ledgerSums(rows);
  const metered = new Map(meter.map((day) => [`${day.model}|${day.day}`, day]));
  for (const [key, sum] of [...sums].sort()) {
    const [model, day] = key.split("|");
    const google = metered.get(key);
    if (!google) {
      result.problems.push(`${day} ${model}: the ledger holds ${sum.calls} call(s), Google's meter none.`);
      continue;
    }
    const counted = meterUsd(prices, google)!;
    result.lines.push(
      `${day} ${model}: ledger ${sum.calls} call(s), ${sum.outputImage} image tokens, ${money(sum.usd)}; meter ${google.requests} request(s), ${google.outputImage} image tokens, ${money(counted)}`,
    );
    if (sum.calls > google.requests) result.problems.push(`${day} ${model}: the ledger holds ${sum.calls} call(s), the meter ${google.requests} request(s).`);
    if (sum.outputImage !== google.outputImage) {
      result.problems.push(
        `${day} ${model}: ${sum.outputImage} image tokens in the ledger, ${google.outputImage} on the meter — a call was not logged, or another user of the key painted with this model that day.`,
      );
    } else if (!within(sum.usd, counted, DAY_TOLERANCE)) {
      result.problems.push(`${day} ${model}: ${money(sum.usd)} in the ledger, ${money(counted)} on the meter at the table's prices.`);
    }
  }
  for (const day of meter.filter((d) => d.requests && !sums.has(`${d.model}|${d.day}`)).sort((a, b) => `${a.day}${a.model}`.localeCompare(`${b.day}${b.model}`))) {
    const usd = meterUsd(prices, day);
    result.others.push(`${day.day} ${day.model}: ${day.requests} request(s), ${usd === null ? "no price in prices.json" : money(usd)}`);
  }
  return result;
}

const METRICS = {
  requests: "generativelanguage.googleapis.com/quota/generate_requests_per_model/usage",
  input: "generativelanguage.googleapis.com/quota/generate_content_paid_tier_input_token_count/usage",
  output: "generativelanguage.googleapis.com/generate_content_usage_output_token_count",
};
/** The input-token meter is kept once per quota limit; this is the project-wide one. */
const INPUT_LIMIT = "GenerateContentPaidTierInputTokensPerModelPerMinute";

interface Series {
  metric: { labels: Record<string, string> };
  points: { interval: { startTime: string }; value: { int64Value?: string } }[];
}

/** The meter's time series as days; `series` maps each of METRICS' names to what the API returned for it. */
export function meterDays(series: Record<keyof typeof METRICS, Series[]>): MeterDay[] {
  const days = new Map<string, MeterDay>();
  const add = (list: Series[], keep: (labels: Record<string, string>) => boolean, field: (labels: Record<string, string>) => keyof Tokens | "requests") => {
    for (const one of list.filter((s) => s.metric.labels.model && keep(s.metric.labels))) {
      for (const point of one.points) {
        const day = point.interval.startTime.slice(0, 10);
        const key = `${one.metric.labels.model}|${day}`;
        const sum = days.get(key) ?? { model: one.metric.labels.model, day, requests: 0, input: 0, outputImage: 0, outputText: 0 };
        sum[field(one.metric.labels)] += Number(point.value.int64Value ?? 0);
        days.set(key, sum);
      }
    }
  };
  add(series.requests, () => true, () => "requests");
  add(series.input, (labels) => labels.limit_name === INPUT_LIMIT, () => "input");
  add(series.output, (labels) => !!labels.output_modality, (labels) => (labels.output_modality === "image" ? "outputImage" : "outputText"));
  return [...days.values()].filter((day) => day.requests || day.input || day.outputImage || day.outputText);
}

const PROJECT_ID = /^[a-z][a-z0-9-]+$/;
const gcloud = (...args: string[]) => execFileSync("gcloud", args, { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim();

/**
 * Google's meter for a Gemini project from `from` (a UTC day) to now. The
 * call is counted against `quotaProject`, which has the Monitoring API; the
 * Gemini projects need none of their own.
 */
export async function fetchMeter(project: string, from: string, quotaProject = process.env.IF_METER_QUOTA_PROJECT ?? "be-water-app"): Promise<MeterDay[]> {
  if (!PROJECT_ID.test(project)) throw new Error(`"${project}" is not a Google Cloud project id.`);
  const token = gcloud("auth", "print-access-token");
  // The day-long sums are aligned to the interval's end: ending at the next UTC midnight makes them UTC days.
  const end = `${new Date(Date.now() + 86_400_000).toISOString().slice(0, 10)}T00:00:00Z`;
  const read = async (metric: string): Promise<Series[]> => {
    const query = new URLSearchParams({
      filter: `metric.type="${metric}"`,
      "interval.startTime": `${from}T00:00:00Z`,
      "interval.endTime": end,
      "aggregation.alignmentPeriod": "86400s",
      "aggregation.perSeriesAligner": "ALIGN_SUM",
    });
    const res = await fetch(`https://monitoring.googleapis.com/v3/projects/${project}/timeSeries?${query}`, {
      headers: { Authorization: `Bearer ${token}`, "x-goog-user-project": quotaProject },
    });
    const data = (await res.json()) as { timeSeries?: Series[]; error?: { message?: string } };
    if (!res.ok) throw new Error(`Cloud Monitoring answered ${res.status} for ${project}: ${data.error?.message}`);
    return data.timeSeries ?? [];
  };
  return meterDays({ requests: await read(METRICS.requests), input: await read(METRICS.input), output: await read(METRICS.output) });
}
