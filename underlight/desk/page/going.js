/** How far a drawing is once this is heard of it. Of several pictures `place` is the one at work and `ofPlace` how far that one is: what was seen of another says nothing about it. */
export function goesOn(before, { share = before?.share ?? 0, number, doing, place, of_place }) {
  const another = place && place !== before?.place
  return { since: Date.now(), ...before, ...another && { preview: undefined, ofPlace: 0 }, share, ...doing && { doing }, ...place && { place }, ...of_place !== undefined && { ofPlace: of_place }, ...number && { preview: number } }
}
