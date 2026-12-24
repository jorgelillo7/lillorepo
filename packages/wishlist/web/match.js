/** Lowercased, without accents, so "camion" finds "Camión". */
export function fold(text) {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();
}

/** A filter taken from the address, or none when the list no longer has that option. */
export const knownFilter = (id, options) => (options?.some((option) => option.id === id) ? id : "");

/** True when every word of the search appears in the gift's name, in any order. */
export function nameMatches(name, search) {
  const words = fold(search).split(/\s+/).filter(Boolean);
  const folded = fold(name);
  return words.every((word) => folded.includes(word));
}
