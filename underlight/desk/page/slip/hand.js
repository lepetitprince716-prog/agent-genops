const hand = /\b(?:hands?|fingers?|thumbs?)\b|手(?![表錶机機套帕提袋链鏈紙帳帐])|指(?!輪)|손(?!님|수건|목|잡이)/i
const mend = /\b(?:fix\w*|repair\w*|mend\w*|correct\w*|wrong|broken|deformed|bad|redraw|too many|(?:extra|six|missing) fingers?)\b|修|坏|壞|畸形|多了|多出|少了|直し|直す|おかし|崩れ|変な|고쳐|고치|이상|잘못/i

/** A hand that is to be mended nearly always fails with every model of this card. */
export const wrongHand = words => hand.test(words) && mend.test(words)
