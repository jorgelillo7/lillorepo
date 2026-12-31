// Reads the text of a picture, away from the page so that it never freezes. It gets the picture
// from the page and answers with lines of text; the only thing it asks the network for is itself.

/* global TesseractCore, importScripts */

let engine = null;
let api = null;

/** Bytes of a gzipped file, telling how many have come. */
async function download(url, told) {
  let answer;
  try {
    answer = await fetch(url);
  } catch {
    throw "offline";
  }
  // A path that is not there answers with the page itself.
  if (!answer.ok || /html/.test(answer.headers.get("content-type") ?? "")) throw "reader";
  const count = new TransformStream({
    transform(chunk, controller) {
      told(chunk.byteLength);
      controller.enqueue(chunk);
    },
  });
  try {
    return new Uint8Array(await new Response(answer.body.pipeThrough(count).pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  } catch {
    throw "offline";
  }
}

async function load(base, parts) {
  // Two instructions on 128 bits: a browser without them says no before anything is downloaded.
  if (!WebAssembly.validate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0, 253, 15, 253, 98, 11]))) throw "unable";
  const all = Object.values(parts).reduce((sum, size) => sum + size, 0);
  let come = 0;
  const told = (size) => self.postMessage({ what: "loading", part: Math.min(1, (come += size) / all) });
  const [program, language] = await Promise.all(Object.keys(parts).map((file) => download(base + file, told)));
  try {
    importScripts(`${base}core.js`);
  } catch {
    throw "offline";
  }
  engine = await TesseractCore({ wasmBinary: program, printErr: () => {}, TesseractProgress: (percent) => self.postMessage({ what: "reading", part: percent / 100 }) });
  engine.FS.writeFile("spa.traineddata", language);
  api = new engine.TessBaseAPI();
  if (api.Init(null, "spa", 1)) throw "reader";
  // The gaps between columns tell a name from its price.
  api.SetVariable("preserve_interword_spaces", "1");
}

function read({ width, height, grey, layout }) {
  const head = new TextEncoder().encode(`P5\n${width} ${height}\n255\n`);
  const picture = new Uint8Array(head.length + grey.length);
  picture.set(head);
  picture.set(grey, head.length);
  engine.FS.writeFile("/input", picture);
  // A ticket held a little askew is set straight first: only whole blocks of text tell by how much.
  api.SetVariable("tessedit_pageseg_mode", "3");
  if (api.SetImageFile(1, 0) === 1) throw "reader";
  api.FindLines();
  const askew = api.GetGradient();
  if (Math.abs(askew) >= 0.005 && Math.abs(askew) < 0.5) api.SetImageFile(1, askew);
  else api.SetImageFile(1, 0);
  api.SetVariable("tessedit_pageseg_mode", layout);
  api.Recognize(null);
  const lines = api.GetUTF8Text().split("\n");
  api.Clear();
  engine.FS.unlink("/input");
  return lines;
}

self.addEventListener("message", async ({ data }) => {
  try {
    self.postMessage({ done: data.load ? await load(data.load, data.parts) : read(data) });
  } catch (error) {
    self.postMessage({ failed: typeof error === "string" ? error : "reader" });
  }
});
