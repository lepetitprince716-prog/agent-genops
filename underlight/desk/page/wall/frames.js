export const GAP = 8, UNDER = 20
/** The room above the frames, and what a number needs under one. */
const ABOVE = 6
const smallest = width => width < 560 ? 74 : 56

/** As many columns as leave the pictures largest. When they would get too small to tell apart, the sheet is longer than the table instead, and the last row that shows is cut: so it is seen that more lies below. */
export function framesIn(count, width, height, ratio) {
  const sizes = Array.from({ length: count }, (_, at) => at + 1).map(columns => ({ columns, wide: Math.min((width - GAP * (columns + 1)) / columns, ((height - 14) / Math.ceil(count / columns) - GAP - UNDER) * ratio) }))
  const best = sizes.reduce((one, other) => other.wide > one.wide ? other : one)
  if (best.wide >= smallest(width)) return best
  const columns = Math.max(3, Math.floor((width - GAP) / (smallest(width) + GAP))), wide = (width - GAP * (columns + 1)) / columns
  const shown = (height - ABOVE) / (wide / ratio + UNDER + GAP), whole = Math.floor(shown)
  if (!whole || Math.ceil(count / columns) <= shown || shown - whole > .3 && shown - whole < .7) return { columns, wide }
  return { columns, wide: Math.min(wide, ((height - ABOVE) / (whole + (shown - whole >= .7 ? 1.3 : .3)) - UNDER - GAP) * ratio) }
}
