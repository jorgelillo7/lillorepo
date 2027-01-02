// The drawings: one glass per drink, and the bottle cap that calls a round.

const SVG = "http://www.w3.org/2000/svg";
const INK = "#1a1210";

/** Each drink's card colour and its drawing in a 64 x 64 box. */
const ART = {
  cana: ["#ffb627", `<path d="M20 20h24l-3 36H23z" fill="#fff1c9"/><path d="M20.600 27h22.800L41 56H23z" fill="#ff9f1c"/><path d="M28 34v14" stroke="#ffe2a3"/><path d="M17 23c-3-6 3-12 8-9 2-7 12-7 14 0 6-3 11 3 8 9-2 3-5 2-7 1-2 4-6 4-8 1-3 3-7 3-9-1-2 1-5 1-6-1z" fill="#fff"/>`],
  doble: ["#ff8a1f", `<path d="M43 27h7c5 0 7 3 7 8v5c0 5-3 9-8 9h-6" fill="none"/><path d="M14 22h30v30c0 3-2 5-5 5H19c-3 0-5-2-5-5z" fill="#ffc93c"/><path d="M23 32v17M29 32v17M35 32v17" stroke="#fff1c9"/><path d="M11 25c-4-6 2-13 8-10 3-7 14-7 17 0 7-3 13 4 9 10-3 3-6 2-8 1-2 5-8 5-10 1-3 4-7 3-8-1-3 2-6 1-8-1z" fill="#fff"/>`],
  tercio: ["#ffd84d", `<path d="M27 8h10v12c0 5 8 8 8 16v18c0 3-2 5-5 5H24c-3 0-5-2-5-5V36c0-8 8-11 8-16z" fill="#a4561f"/><path d="M19 37h26v13H19z" fill="#fff"/><path d="M25 43.500h14" stroke="#e5383b"/><path d="M24.500 5h15v5h-15z" fill="#e5383b"/><path d="M32 16v5" stroke="#e0a066"/>`],
  sin: ["#4fd8a0", `<path d="M27 7h10v10c0 5 11 6 11 14v24c0 3-2 5-5 5H21c-3 0-5-2-5-5V31c0-8 11-9 11-14z" fill="#1f7a4d"/><path d="M24.500 4h15v5h-15z" fill="#fff"/><path d="M32 14v5" stroke="#7fd6a8"/><path d="M16 30h32v24H16z" fill="#fff"/><path d="M24.3 35c2.400 0 3.400 2.700 3.400 7s-1 7-3.400 7-3.400-2.700-3.400-7 1-7 3.400-7zM39.7 35c2.400 0 3.400 2.700 3.400 7s-1 7-3.400 7-3.400-2.700-3.400-7 1-7 3.400-7z" stroke="#1769c2" stroke-width="3.600"/><path d="M32.300 48.500l-.800 2" stroke="#1769c2" stroke-width="3.400"/>`],
  vermu: ["#ff6b5e", `<path d="M13 20h38l-4 32c0 3-2 5-5 5H22c-3 0-5-2-5-5z" fill="#ffe9dc"/><path d="M14.600 31h34.800L47 52c0 3-2 5-5 5H22c-3 0-5-2-5-5z" fill="#a3161c"/><path d="M22 36l9-3 3 9-9 3z" fill="#ffd2c4"/><circle cx="46" cy="18" r="11" fill="#ff9f1c"/><path d="M46 11v14M39 18h14" stroke="#ffe2a3"/><path d="M16 8l20 38" /><circle cx="33" cy="41" r="5.500" fill="#c5e04a"/>`],
  vino: ["#ff9fbe", `<path d="M19 8h26c3 14-1 27-13 27S16 22 19 8z" fill="#fff"/><path d="M17.800 19h28.400C46 28 41 35 32 35s-14-7-14.200-16z" fill="#8f1239"/><path d="M32 35v20M21 56h22" fill="none"/><path d="M24 24c1 3 3 5 5 6" stroke="#ff9fbe" fill="none"/>`],
  refresco: ["#5cc8ff", `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#e5383b"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M18 38c9 0 9-12 18-12h10v9c-10 0-10 11-19 11h-9z" fill="#fff"/><path d="M28 9h8" />`],
  mosto: ["#c5e04a", `<path d="M33 17c0-5 2-8 6-10" fill="none"/><path d="M33 15c5-6 13-6 18-2-4 6-12 7-18 2z" fill="#4c9f38"/><g fill="#8a4fff"><circle cx="21" cy="24" r="7"/><circle cx="33" cy="23" r="7"/><circle cx="45" cy="25" r="7"/><circle cx="27" cy="35" r="7"/><circle cx="39" cy="35" r="7"/><circle cx="33" cy="47" r="7"/></g>`],
  cubata: ["#ff8ad8", `<path d="M43 4L36 40" fill="none"/><path d="M17 15h30l-3 43H20z" fill="#fff"/><path d="M17.700 24h28.600L44 58H20z" fill="#5b2b17"/><path d="M22 28l9-2 2 9-9 2zM32 39l9 1-1 9-9-1z" fill="#d9f3ff"/><path d="M4 23a12 12 0 0 1 24-3z" fill="#c5e04a"/><path d="M16 21v-7" stroke="#fff"/>`],
  agua: ["#8fe3ff", `<path d="M26 5h12v8c0 4 7 6 7 13v28c0 3-2 5-5 5H24c-3 0-5-2-5-5V26c0-7 7-9 7-13z" fill="#fff"/><path d="M19 34c5-4 8 3 13 0s8-3 13 0v20c0 3-2 5-5 5H24c-3 0-5-2-5-5z" fill="#2f9df4"/><path d="M26 12h12" fill="none"/>`],
  cafe: ["#e8b679", `<path d="M22 6c-4 4 4 7 0 12M32 6c-4 4 4 7 0 12" fill="none"/><path d="M42 29h5c10 0 10 15-3 15h-4" fill="none"/><path d="M12 25h32v13c0 9-6 14-16 14S12 47 12 38z" fill="#fff"/><path d="M14.500 30h27" stroke="#6f3d1e" stroke-width="5"/><path d="M8 57h40" fill="none"/>`],
  otra: ["#cbbcff", `<path d="M7 11h50L32 37z" fill="#fff"/><path d="M15.700 20h32.600L32 37z" fill="#ff5da2"/><path d="M32 37v19M20 57h24" fill="none"/><path d="M47 3L34 26" fill="none"/><circle cx="35" cy="24" r="4.500" fill="#c5e04a"/>`],
};

/** Orders with a drawing of their own, by their key; the others take the one of their card. @type {Record<string, string>} */
const LOOKS = {
  "refresco:coca-cola zero": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#3b3432"/><path d="M18 15h28M18 50h28" stroke="#fff" stroke-width="2.500"/><path d="M32 21c5 0 7.500 4 7.500 11S37 43 32 43s-7.500-4-7.500-11S27 21 32 21z" stroke="#fff" stroke-width="5"/><path d="M28 9h8"/>`,
  "refresco:coca-cola zero zero": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#fff"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M26 24c2.500 0 3.500 3 3.500 8s-1 8-3.500 8-3.500-3-3.500-8 1-8 3.500-8zM38 24c2.500 0 3.500 3 3.500 8s-1 8-3.500 8-3.500-3-3.500-8 1-8 3.500-8z" stroke="#e5383b" stroke-width="3.800"/><path d="M28 9h8"/>`,
  "refresco:fanta naranja": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#ff8a1f"/><path d="M18 15h28M18 50h28" fill="none"/><circle cx="32" cy="32.500" r="10" fill="#ffd08a"/><path d="M32 25v15M25.500 28.700l13 7.600M25.500 36.300l13-7.600" stroke="#ff8a1f" stroke-width="2.600"/><path d="M28 9h8"/>`,
  "refresco:fanta limón": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#ffe14d"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M20.500 32.500c3-1 4-8.500 11.500-8.500s8.500 7.500 11.500 8.500c-3 1-4 8.500-11.500 8.500s-8.500-7.500-11.500-8.500z" fill="#fff6b0"/><path d="M28 30c1-1.500 2.500-2.200 4-2.200" stroke="#fff"/><path d="M28 9h8"/>`,
  "refresco:sprite": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#2fae5b"/><path d="M18 15h28M18 50h28" fill="none"/><circle cx="32" cy="32.500" r="10" fill="#e9f7a0"/><path d="M32 25v15M25.500 28.700l13 7.600M25.500 36.300l13-7.600" stroke="#2fae5b" stroke-width="2.600"/><path d="M28 9h8"/>`,
  "refresco:aquarius": `<path d="M18 15l5-6h18l5 6v35l-5 6H23l-5-6z" fill="#fff"/><path d="M18 15h28M18 50h28" fill="none"/><path d="M32 21c5 7 8 10.500 8 15a8 8 0 0 1-16 0c0-4.500 3-8 8-15z" fill="#2f9df4"/><path d="M28.500 36c0 2 1 3.300 2.800 3.800" stroke="#bfe3ff" stroke-width="2.600"/><path d="M28 9h8"/>`,
  "refresco:nestea": `<path d="M41 4L36 30" fill="none"/><path d="M15 14h31l-4 44H19z" fill="#fff"/><path d="M15.800 23h29.400L42 58H19z" fill="#c8701f"/><path d="M21 30l9-2 2 9-9 2zM31 42l8 1-1 8-8-1z" fill="#ffd9a0"/><circle cx="47" cy="17" r="10" fill="#ffe14d"/><path d="M47 11.500v11M41.500 17h11" stroke="#fff6b0"/>`,
  "refresco:tónica": `<path d="M27 9h10v10c0 5 8 7 8 15v20c0 3-2 5-5 5H24c-3 0-5-2-5-5V34c0-8 8-10 8-15z" fill="#eafaff"/><path d="M19 37h26v12H19z" fill="#ffd84d"/><path d="M24.500 5h15v5h-15z" fill="#ffd84d"/><path d="M32 20v.1M28 28v.1M36 29v.1M32 32.500v.1" stroke="#2f9df4" stroke-width="4"/><path d="M26 43h12"/>`,
  "vino:vino blanco": `<path d="M19 8h26c3 14-1 27-13 27S16 22 19 8z" fill="#fff"/><path d="M17.800 19h28.400C46 28 41 35 32 35s-14-7-14.200-16z" fill="#f6dc6b"/><path d="M32 35v20M21 56h22" fill="none"/><path d="M24 24c1 3 3 5 5 6" stroke="#fff6c9" fill="none"/>`,
  "vino:verdejo": `<path d="M19 8h26c3 14-1 27-13 27S16 22 19 8z" fill="#fff"/><path d="M17.800 19h28.400C46 28 41 35 32 35s-14-7-14.200-16z" fill="#d9e06a"/><path d="M32 35v20M21 56h22" fill="none"/><path d="M24 24c1 3 3 5 5 6" stroke="#f7fbc4" fill="none"/>`,
  "vino:vino rosado": `<path d="M19 8h26c3 14-1 27-13 27S16 22 19 8z" fill="#fff"/><path d="M17.800 19h28.400C46 28 41 35 32 35s-14-7-14.200-16z" fill="#ff7f8f"/><path d="M32 35v20M21 56h22" fill="none"/><path d="M24 24c1 3 3 5 5 6" stroke="#ffd0d6" fill="none"/>`,
  "otra:clara": `<path d="M17 18h28l-3.500 40H20.500z" fill="#fff6c9"/><path d="M17.700 27h26.600L41.500 58H20.500z" fill="#ffd84d"/><path d="M26 37v13" stroke="#fff6c9"/><path d="M15 23c-3-6 3-12 8-9 2-7 12-7 14 0 6-3 11 3 8 9-2 3-5 2-7 1-2 4-6 4-8 1-3 3-7 3-9-1-2 1-5 1-6-1z" fill="#fff"/><circle cx="46" cy="40" r="11" fill="#ffe14d"/><path d="M46 33.500v13M39.500 40h13" stroke="#fff6b0"/>`,
  "otra:tinto de verano": `<path d="M39 4L34 34" fill="none"/><path d="M15 14h31l-4 44H19z" fill="#fff"/><path d="M15.800 23h29.400L42 58H19z" fill="#b3173f"/><path d="M21 30l9-2 2 9-9 2zM31 42l8 1-1 8-8-1z" fill="#ffc2d0"/><circle cx="47" cy="17" r="10" fill="#ffe14d"/><path d="M47 11.500v11M41.500 17h11" stroke="#fff6b0"/>`,
  "otra:sidra": `<path d="M17 6h9v13c0 5 7 8 7 16v19c0 3-2 5-5 5H15c-3 0-5-2-5-5V35c0-8 7-11 7-16z" fill="#2c8a4b"/><path d="M10 38h23v13H10z" fill="#fff"/><path d="M36 30h20l-3 29H39z" fill="#fff"/><path d="M37.500 45h17L53 59H39z" fill="#f2c230"/>`,
  "otra:zumo": `<path d="M28 4l5 30" fill="none"/><path d="M17 16h28l-4 42H21z" fill="#fff"/><path d="M17.800 25h26.400L41 58H21z" fill="#ffa62b"/><path d="M26 35v12" stroke="#ffe2a3"/><circle cx="46" cy="19" r="11" fill="#ff8a1f"/><path d="M46 12.500v13M39.500 19h13" stroke="#ffe2a3"/>`,
  "otra:chupito": `<path d="M17 22h30l-4.500 35h-21z" fill="#fff"/><path d="M18.400 32h27.200L43 51H21z" fill="#c8701f"/><path d="M26 37l1 8" stroke="#ffd9a0"/>`,
  "otra:zurito": `<path d="M18 30h28l-3 27H21z" fill="#fff1c9"/><path d="M18.600 36h26.800L43 57H21z" fill="#ffa62b"/><path d="M27 42v8" stroke="#ffe2a3"/><path d="M16 33c-3-6 3-11 8-8 2-7 13-7 15 0 6-3 11 2 8 8-2 3-5 2-7 1-2 4-7 4-9 1-3 3-7 2-8-1-3 2-6 1-7-1z" fill="#fff"/>`,
  "agua:agua con gas": `<path d="M26 5h12v8c0 4 7 6 7 13v28c0 3-2 5-5 5H24c-3 0-5-2-5-5V26c0-7 7-9 7-13z" fill="#fff"/><path d="M19 29c5-4 8 3 13 0s8-3 13 0v25c0 3-2 5-5 5H24c-3 0-5-2-5-5z" fill="#2f9df4"/><path d="M27 52v.1M36 48v.1M28 42v.1M37 38v.1M32 20v.1" stroke="#fff" stroke-width="4.600"/><path d="M26 12h12" fill="none"/>`,
  "cafe:café solo": `<path d="M27 11c-4 4 4 7 0 12" fill="none"/><path d="M39 33h4c8 0 8 12-3 12h-3" fill="none"/><path d="M15 29h25v10c0 8-5 12-12.500 12S15 47 15 39z" fill="#fff"/><path d="M17.500 34h20" stroke="#3a1d0e" stroke-width="5"/><path d="M10 57h36" fill="none"/>`,
  "cafe:cortado": `<path d="M17 15h30l-4 43H21z" fill="#fff"/><path d="M18 25h28l-1 11H19z" fill="#f3dfc0"/><path d="M19 36h26l-2 22H21z" fill="#7a431f"/><path d="M26 42l.700 8" stroke="#c98d5c"/>`,
  "cafe:café con leche": `<path d="M22 6c-4 4 4 7 0 12M32 6c-4 4 4 7 0 12" fill="none"/><path d="M42 29h5c10 0 10 15-3 15h-4" fill="none"/><path d="M12 25h32v13c0 9-6 14-16 14S12 47 12 38z" fill="#fff"/><path d="M14.500 30h27" stroke="#d9a066" stroke-width="5"/><path d="M8 57h40" fill="none"/>`,
  "cafe:café con hielo": `<path d="M15 14h34l-4 44H19z" fill="#fff"/><path d="M15.800 24h32.400L45 58H19z" fill="#5b2b17"/><path d="M21 29l11-2 2 11-11 2zM33 42l10 1-1 9-10-1z" fill="#d9f3ff"/>`,
  "cafe:descafeinado": `<path d="M22 6c-4 4 4 7 0 12M32 6c-4 4 4 7 0 12" fill="none"/><path d="M42 29h5c10 0 10 15-3 15h-4" fill="none"/><path d="M12 25h32v13c0 9-6 14-16 14S12 47 12 38z" fill="#bfe3ff"/><path d="M14.500 30h27" stroke="#6f3d1e" stroke-width="5"/><path d="M8 57h40" fill="none"/>`,
};
/** The drawing of an order, from its key: the drink and, when it has one, its name. */
export const looksOf = (/** @type {string} */ of) => LOOKS[of] ?? (ART[of.split(":")[0]] ?? ART.otra)[1];

/** @param {string} of @param {string} [className] */
export function drinkIcon(of, className = "glass") {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<g stroke="${INK}" stroke-width="3.400" stroke-linejoin="round" stroke-linecap="round" fill="none">${looksOf(of)}</g>`;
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
