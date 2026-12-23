// The invitation as a QR code. Loaded only when the sheet that shows it opens.

import { qrcode } from "./vendor/qrcode.js";

const SVG = "http://www.w3.org/2000/svg";
const MARGIN = 3;

export function qrCode(/** @type {string} */ text) {
  const code = qrcode(0, "M");
  code.addData(text);
  code.make();
  const size = code.getModuleCount();
  let path = "";
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (code.isDark(y, x)) path += `M${x + MARGIN} ${y + MARGIN}h1v1h-1z`;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", `0 0 ${size + 2 * MARGIN} ${size + 2 * MARGIN}`);
  svg.setAttribute("class", "qr");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Código QR para entrar en la mesa");
  svg.setAttribute("shape-rendering", "crispEdges");
  const dark = document.createElementNS(SVG, "path");
  dark.setAttribute("d", path);
  dark.setAttribute("fill", "#1a1210");
  svg.append(dark);
  return svg;
}
