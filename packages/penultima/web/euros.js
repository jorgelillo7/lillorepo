// Amounts as people write them in Spain.

/** @param {number} cents @param {boolean} [sign] whether the euro sign goes with it */
export function euros(cents, sign = true) {
  const text = new Intl.NumberFormat("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(cents / 100);
  return sign ? `${text} €` : text;
}

/** Cents of "21,50", "21.5", "21" or "21 €"; null when empty and NaN when it is not an amount. */
export function parseEuros(/** @type {string} */ text) {
  const plain = text.replace(/[\s€]/g, "");
  if (!plain) return null;
  if (!/^\d{1,4}([.,]\d{1,2})?$/.test(plain)) return NaN;
  return Math.round(Number(plain.replace(",", ".")) * 100);
}
