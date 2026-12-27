import { lies } from '../brothers.js'

/** One of several, laid on top to go on with, lies in its group already. */
function isPicked({ source, pieces }, versions) {
  const from = versions.find(({ id }) => id === source)
  return Boolean(from) && pieces.length > 0 && pieces.every(({ file }) => file && from.pieces.some(its => its.file === file))
}

/** What the feed shows of a sheet, by the same rule as `list_drawn` on the server; what failed in front of the person stays as well. */
export const isPress = (version, _, versions) => Boolean(version.card) && (['waiting', 'drawing', 'failed'].includes(version.state) || version.pieces.some(lies)) && !isPicked(version, versions)
