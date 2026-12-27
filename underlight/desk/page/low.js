/** What stands over and under a picture that has the width of a pane for itself: the bars and the words, or the open rulers. And what stands beside it. */
const STACKED = 454, WITH_RULERS = 733, BESIDE = 364

export const isPane = (width = innerWidth) => width <= 1100

/**
 * The one rule for low windows; the page carries it as the class `low` while a picture lies there. In a pane it says that the picture is larger beside the words than over them,
 * in a wide window, where it always stands beside them, that the envelopes would take too much of its height. An upright picture lies beside the words anyway and is measured as a square.
 */
export function isLow(ratio, rulers, width = innerWidth, height = innerHeight) {
  if (!isPane(width)) return height < 800
  return width > (rulers ? 680 : 560) && width - BESIDE > (height - (rulers ? WITH_RULERS : STACKED)) * Math.max(ratio, 1)
}
