// The drawings: one glass per drink, and the bottle cap that calls a round.

const SVG = "http://www.w3.org/2000/svg";
const INK = "#1a1210";

/** Each drink's card colour and its drawing in a 64 x 64 box. */
const ART = {
  cana: ["#ffb627", `<path d="M20 20h24l-3 36H23z" fill="#fff1c9"/><path d="M20.600 27h22.800L41 56H23z" fill="#ff9f1c"/><path d="M28 34v14" stroke="#ffe2a3"/><path d="M17 23c-3-6 3-12 8-9 2-7 12-7 14 0 6-3 11 3 8 9-2 3-5 2-7 1-2 4-6 4-8 1-3 3-7 3-9-1-2 1-5 1-6-1z" fill="#fff"/>`],
  doble: ["#ff8a1f", `<path d="M43 27h7c5 0 7 3 7 8v5c0 5-3 9-8 9h-6" fill="none"/><path d="M14 22h30v30c0 3-2 5-5 5H19c-3 0-5-2-5-5z" fill="#ffc93c"/><path d="M23 32v17M29 32v17M35 32v17" stroke="#fff1c9"/><path d="M11 25c-4-6 2-13 8-10 3-7 14-7 17 0 7-3 13 4 9 10-3 3-6 2-8 1-2 5-8 5-10 1-3 4-7 3-8-1-3 2-6 1-8-1z" fill="#fff"/>`],
  tercio: ["#ffd84d", `<path d="M27 8h10v12c0 5 8 8 8 16v18c0 3-2 5-5 5H24c-3 0-5-2-5-5V36c0-8 8-11 8-16z" fill="#a4561f"/><path d="M19 37h26v13H19z" fill="#fff"/><path d="M25 43.500h14" stroke="#e5383b"/><path d="M24.500 5h15v5h-15z" fill="#e5383b"/><path d="M32 16v5" stroke="#e0a066"/>`],
  sin: ["#4fd8a0", `<path d="M26 8h12v7c0 6 15 8 15 19v20c0 3-2 5-5 5H16c-3 0-5-2-5-5V34c0-11 15-13 15-19z" fill="#1f7a4d"/><path d="M24.500 4h15v5.500h-15z" fill="#fff"/><path d="M32 15v6" stroke="#7fd6a8"/><path d="M11 33h42v19H11z" fill="#fff"/><path d="M22 37.500c3 0 4.500 2 4.500 5s-1.500 5-4.500 5-4.500-2-4.500-5 1.500-5 4.500-5zM42 37.500c3 0 4.500 2 4.500 5s-1.500 5-4.500 5-4.500-2-4.500-5 1.500-5 4.500-5zM32.500 46.500l-1 2.500"/>`],
  vermu: ["#ff6b5e", `<path d="M13 20h38l-4 32c0 3-2 5-5 5H22c-3 0-5-2-5-5z" fill="#ffe9dc"/><path d="M14.600 31h34.800L47 52c0 3-2 5-5 5H22c-3 0-5-2-5-5z" fill="#a3161c"/><path d="M22 36l9-3 3 9-9 3z" fill="#ffd2c4"/><circle cx="46" cy="18" r="11" fill="#ff9f1c"/><path d="M46 11v14M39 18h14" stroke="#ffe2a3"/><path d="M16 8l20 38" /><circle cx="33" cy="41" r="5.500" fill="#c5e04a"/>`],
  vino: ["#ff9fbe", `<path d="M19 8h26c3 14-1 27-13 27S16 22 19 8z" fill="#fff"/><path d="M17.800 19h28.400C46 28 41 35 32 35s-14-7-14.200-16z" fill="#8f1239"/><path d="M32 35v20M21 56h22" fill="none"/><path d="M24 24c1 3 3 5 5 6" stroke="#ff9fbe" fill="none"/>`],
  refresco: ["#5cc8ff", `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#e5383b"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M18 38c9 0 9-12 18-12h10v9c-10 0-10 11-19 11h-9z" fill="#fff"/><path d="M28 9h8" />`],
  zero: ["#5cc8ff", `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#3b3432"/><path d="M18 15h28M18 50h28" stroke="#fff" stroke-width="2.500"/><path d="M32 21c5 0 7.500 4 7.500 11S37 43 32 43s-7.500-4-7.500-11S27 21 32 21z" stroke="#fff" stroke-width="5"/><path d="M28 9h8"/>`],
  zerozero: ["#5cc8ff", `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#fff"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M26 24c2.500 0 3.500 3 3.500 8s-1 8-3.500 8-3.500-3-3.500-8 1-8 3.500-8zM38 24c2.500 0 3.500 3 3.500 8s-1 8-3.500 8-3.500-3-3.500-8 1-8 3.500-8z" stroke="#e5383b" stroke-width="3.800"/><path d="M28 9h8"/>`],
  mosto: ["#c5e04a", `<path d="M33 17c0-5 2-8 6-10" fill="none"/><path d="M33 15c5-6 13-6 18-2-4 6-12 7-18 2z" fill="#4c9f38"/><g fill="#8a4fff"><circle cx="21" cy="24" r="7"/><circle cx="33" cy="23" r="7"/><circle cx="45" cy="25" r="7"/><circle cx="27" cy="35" r="7"/><circle cx="39" cy="35" r="7"/><circle cx="33" cy="47" r="7"/></g>`],
  cubata: ["#ff8ad8", `<path d="M43 4L36 40" fill="none"/><path d="M17 15h30l-3 43H20z" fill="#fff"/><path d="M17.700 24h28.600L44 58H20z" fill="#5b2b17"/><path d="M22 28l9-2 2 9-9 2zM32 39l9 1-1 9-9-1z" fill="#d9f3ff"/><path d="M4 23a12 12 0 0 1 24-3z" fill="#c5e04a"/><path d="M16 21v-7" stroke="#fff"/>`],
  agua: ["#8fe3ff", `<path d="M26 5h12v8c0 4 7 6 7 13v28c0 3-2 5-5 5H24c-3 0-5-2-5-5V26c0-7 7-9 7-13z" fill="#fff"/><path d="M19 34c5-4 8 3 13 0s8-3 13 0v20c0 3-2 5-5 5H24c-3 0-5-2-5-5z" fill="#2f9df4"/><path d="M26 12h12" fill="none"/>`],
  cafe: ["#e8b679", `<path d="M22 6c-4 4 4 7 0 12M32 6c-4 4 4 7 0 12" fill="none"/><path d="M42 29h5c10 0 10 15-3 15h-4" fill="none"/><path d="M12 25h32v13c0 9-6 14-16 14S12 47 12 38z" fill="#fff"/><path d="M14.500 30h27" stroke="#6f3d1e" stroke-width="5"/><path d="M8 57h40" fill="none"/>`],
  otra: ["#cbbcff", `<path d="M7 11h50L32 37z" fill="#fff"/><path d="M15.700 20h32.600L32 37z" fill="#ff5da2"/><path d="M32 37v19M20 57h24" fill="none"/><path d="M47 3L34 26" fill="none"/><circle cx="35" cy="24" r="4.500" fill="#c5e04a"/>`],
};

/** Colas that have a can of their own, by the key of their order. @type {Record<string, string>} */
const CANS = { "refresco:coca-cola zero": "zero", "refresco:coca-cola zero zero": "zerozero" };
/** The drawing of an order, from its key: the drink and, when it has one, its name. */
export const looksOf = (/** @type {string} */ of) => CANS[of] ?? of.split(":")[0];

/** @param {string} of @param {string} [className] */
export function drinkIcon(of, className = "glass") {
  const id = looksOf(of);
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<g stroke="${INK}" stroke-width="3.400" stroke-linejoin="round" stroke-linecap="round" fill="none">${(ART[id] ?? ART.otra)[1]}</g>`;
  return svg;
}

export const drinkColour = (/** @type {string} */ id) => (ART[id] ?? ART.otra)[0];

export function backIcon() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<path d="M15 4l-8 8 8 8" fill="none" stroke="currentColor" stroke-width="3.500" stroke-linecap="round" stroke-linejoin="round"/>`;
  return svg;
}

export function bellIcon() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<path d="M12 2a2 2 0 0 0-2 2v.300A6.500 6.500 0 0 0 5.500 10.500V15L3.500 17.500V19h17v-1.500L18.500 15v-4.500A6.500 6.500 0 0 0 14 4.300V4a2 2 0 0 0-2-2zM9.500 20.500a2.500 2.500 0 0 0 5 0z" fill="currentColor"/>`;
  return svg;
}

/** A ticket and the camera that reads it, in a 96 x 80 box. */
export function photoArt() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 96 80");
  svg.setAttribute("class", "photo-art");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<g stroke="${INK}" stroke-width="3.400" stroke-linejoin="round" stroke-linecap="round" fill="none"><g transform="rotate(-7 28 40)"><path d="M8 7l5 4 5-4 5 4 5-4 5 4 5-4 5 4 5-4v62l-5 4-5-4-5 4-5-4-5 4-5-4-5 4-5-4z" fill="#fff"/><path d="M15 22h14M15 32h10M15 42h12M36 22h5M36 32h5M36 42h5"/><path d="M15 55h11M34 55h7" stroke="#e5383b" stroke-width="5"/></g><path d="M52 37l4-8h14l4 8h12c3 0 5 2 5 5v25c0 3-2 5-5 5H42c-3 0-5-2-5-5V42c0-3 2-5 5-5z" fill="#ff9f1c"/><circle cx="64" cy="54" r="12" fill="#fff"/><circle cx="64" cy="54" r="6" fill="#5cc8ff"/><path d="M82 45h1"/></g>`;
  return svg;
}

/** The scalloped edge of a bottle cap in a 200 x 200 box. */
export function capPath(teeth = 21, outer = 97, inner = 87) {
  const at = (/** @type {number} */ angle, /** @type {number} */ r) => `${(100 + r * Math.cos(angle)).toFixed(1)} ${(100 + r * Math.sin(angle)).toFixed(1)}`;
  const step = (2 * Math.PI) / teeth;
  let path = `M${at(0, inner)}`;
  for (let i = 0; i < teeth; i++) path += `Q${at(step * (i + 0.5), outer * 1.12)} ${at(step * (i + 1), inner)}`;
  return `${path}Z`;
}

export function capArt() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "-6 -6 212 212");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML =
    `<path d="${capPath()}" fill="#d96f00" transform="translate(0 6)"/>` +
    `<path class="cap-top" d="${capPath()}" fill="#ff9f1c"/>` +
    `<circle cx="100" cy="100" r="74" fill="none" stroke="#ffc46b" stroke-width="4"/>` +
    `<path d="M42 78a62 62 0 0 1 36-36" fill="none" stroke="#fff1d6" stroke-width="7" stroke-linecap="round"/>`;
  return svg;
}
