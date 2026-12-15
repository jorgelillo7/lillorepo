// Claims grouped by the name each guest typed, for the admin's «Por persona» view.

/**
 * One group per claimer name (case and spaces ignored; no name is «Sin nombre»), each
 * with its bought and its reserved gifts, newest first. Groups with more bought come
 * first, then by name. Claims whose gift is gone are left out.
 */
export function byPerson(gifts, claims) {
  const giftById = new Map(gifts.map((gift) => [gift.id, gift]));
  const groups = new Map();
  for (const claim of claims) {
    const gift = giftById.get(claim.id);
    if (!gift) continue;
    const name = claim.name?.trim() || "Sin nombre";
    const key = name.toLocaleLowerCase("es");
    if (!groups.has(key)) groups.set(key, { name, bought: [], reserved: [] });
    groups.get(key)[claim.boughtAt ? "bought" : "reserved"].push({ gift, claim });
  }
  const newest = (field) => (a, b) => (b.claim[field] ?? "").localeCompare(a.claim[field] ?? "");
  return [...groups.values()]
    .map((group) => ({
      ...group,
      bought: group.bought.sort(newest("boughtAt")),
      reserved: group.reserved.sort(newest("reservedAt")),
    }))
    .sort((a, b) => b.bought.length - a.bought.length || a.name.localeCompare(b.name, "es"));
}
