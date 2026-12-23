/**
 * What lies on the table when news of its sheet comes. While a tool lies on a picture, that picture stays, whatever came on top of it elsewhere.
 * `before` is the sheet as it lies here, `sheet` what the desk tells of it, `inHand` whether a tool lies on it.
 * `stays` is the version that was kept, empty where the sheet is as the desk has it. `came` are versions that were not there before.
 */
export function staying(before, sheet, inHand) {
  const here = inHand && before && before.id === sheet?.id && before.versions.find(({ id }) => id === before.now)
  const still = here && sheet.versions.find(({ id }) => id === here.id)
  if (!still || sheet.now === here.id || still.picture !== here.picture) return { sheet, stays: '', came: [] }
  const known = new Set(before.versions.map(({ id }) => id))
  return { sheet: { ...sheet, now: here.id }, stays: here.id, came: sheet.versions.map(({ id }) => id).filter(id => !known.has(id)) }
}
