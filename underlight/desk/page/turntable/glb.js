/** Reads the GLB files this pack writes: one surface, at most three pictures, bones without turns of their own above them. */
const KIND = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }
const WIDE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }

export const addressOf = of => {
  const cut = of.lastIndexOf('/')
  return `/api/view?${new URLSearchParams({ filename: of.slice(cut + 1), subfolder: of.slice(0, Math.max(cut, 0)), type: 'output' })}`
}

const known = new Map()

/** The last four stay, so that one can go to and fro between two versions. */
export function fetchSolid(of) {
  const there = known.get(of) ?? fetch(addressOf(of)).then(async answer => {
    if (!answer.ok) throw new Error(`no ${of}`)
    return read(await answer.arrayBuffer())
  })
  known.delete(of)
  known.set(of, there)
  there.catch(() => known.delete(of))
  while (known.size > 4) known.delete(known.keys().next().value)
  return there
}

export async function read(buffer) {
  const view = new DataView(buffer), long = view.getUint32(12, true)
  if (view.getUint32(0, true) !== 0x46546C67) throw new Error('no GLB')
  const told = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, long))), begin = 28 + long
  const bytes = number => { const { byteOffset = 0, byteLength } = told.bufferViews[number]; return [begin + byteOffset, byteLength] }
  const values = number => {
    const { bufferView, byteOffset = 0, componentType, count, type } = told.accessors[number]
    return new KIND[componentType](buffer.slice(bytes(bufferView)[0] + byteOffset, bytes(bufferView)[0] + byteOffset + count * WIDE[type] * KIND[componentType].BYTES_PER_ELEMENT))
  }
  const part = told.meshes[0].primitives[0], has = part.attributes, material = told.materials?.[part.material] ?? {}, surface = material.pbrMetallicRoughness ?? {}
  const picture = async texture => {
    if (!texture) return null
    const { bufferView, mimeType } = told.images[told.textures[texture.index].source], [from, size] = bytes(bufferView)
    return createImageBitmap(new Blob([new Uint8Array(buffer, from, size)], { type: mimeType }), { colorSpaceConversion: 'none' })
  }
  const [dye, bumps, shine] = globalThis.createImageBitmap ? await Promise.all([surface.baseColorTexture, material.normalTexture, surface.metallicRoughnessTexture].map(picture)) : []
  const points = values(has.POSITION), { min, max } = told.accessors[has.POSITION]
  return { points, looks: values(has.NORMAL), faces: values(part.indices), ...'TEXCOORD_0' in has && { spots: values(has.TEXCOORD_0) }, dye, bumps, shine, low: min, high: max, ...told.skins && { bones: bonesOf(told, values), heldBy: values(has.JOINTS_0), held: values(has.WEIGHTS_0) } }
}

function bonesOf(told, values) {
  const { joints, inverseBindMatrices } = told.skins[0], rests = values(inverseBindMatrices)
  return joints.map((node, number) => ({ name: told.nodes[node].name, before: joints.findIndex(other => told.nodes[other].children?.includes(node)), out: rests.subarray(number * 16, number * 16 + 16) }))
}

/** The skin in another size, standing on zero with its middle above it. */
export function inSize(solid, size) {
  const { points, looks, low, high } = solid, count = points.length, made = new Float32Array(count), turned = new Float32Array(count)
  const times = size.map((wide, axis) => wide / Math.max(high[axis] - low[axis], 1e-9)), middle = [(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2]
  for (let n = 0; n < count; n++) { made[n] = (points[n] - middle[n % 3]) * times[n % 3]; turned[n] = looks[n] / times[n % 3] }
  return { ...solid, points: made, looks: turned }
}

/** On the way from one pose to another. A bone that a pose does not name stands as it was made. */
export function between(one, two, share) {
  const made = {}
  for (const name of new Set([...Object.keys(one ?? {}), ...Object.keys(two ?? {})])) {
    const a = one?.[name] ?? STRAIGHT, b = two?.[name] ?? STRAIGHT, x = [], y = []
    for (let row = 0; row < 3; row++) { x.push(a[row * 3] + (b[row * 3] - a[row * 3]) * share); y.push(a[row * 3 + 1] + (b[row * 3 + 1] - a[row * 3 + 1]) * share) }
    const long = Math.hypot(...x)
    if (long < 0.05) { made[name] = b; continue }
    const u = x.map(value => value / long), over = u.reduce((sum, value, row) => sum + value * y[row], 0), rest = y.map((value, row) => value - over * u[row]), wide = Math.hypot(...rest)
    if (wide < 0.05) { made[name] = b; continue }
    const v = rest.map(value => value / wide)
    made[name] = [0, 1, 2].flatMap(row => [u[row], v[row], u[(row + 1) % 3] * v[(row + 2) % 3] - u[(row + 2) % 3] * v[(row + 1) % 3]])
  }
  return made
}

const STRAIGHT = [1, 0, 0, 0, 1, 0, 0, 0, 1]

/** The skin after its bones were turned, as `solid/form.py` does it. `turns` gives nine numbers for a bone, row by row, in the space of the thing. */
export function posed(solid, turns) {
  const { bones, heldBy, held, points, looks } = solid, moves = []
  const order = [], add = before => bones.forEach((bone, number) => { if (bone.before === before) { order.push(number); add(number) } })
  add(-1)
  for (const number of order) {
    const { before, name, out } = bones[number], above = moves[before] ?? [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0], turn = turns[name]
    if (!turn) { moves[number] = above; continue }
    const from = placeOf(out), r = turn
    const own = [0, 1, 2].flatMap(row => [r[row * 3], r[row * 3 + 1], r[row * 3 + 2], from[row] - r[row * 3] * from[0] - r[row * 3 + 1] * from[1] - r[row * 3 + 2] * from[2]])
    moves[number] = joined(above, own)
  }
  const made = new Float32Array(points.length), turned = new Float32Array(looks.length), low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity], m = new Float64Array(12)
  for (let n = 0; n < points.length / 3; n++) {
    m.fill(0)
    let all = 0
    for (let k = n * 4; k < n * 4 + 4; k++) { const share = held[k]; if (share) { all += share; const its = moves[heldBy[k]]; for (let c = 0; c < 12; c++) m[c] += its[c] * share } }
    const at = n * 3, x = points[at], y = points[at + 1], z = points[at + 2], a = looks[at], b = looks[at + 1], c = looks[at + 2], by = 1 / (all || 1)
    for (let row = 0; row < 3; row++) {
      const r = row * 4, value = (m[r] * x + m[r + 1] * y + m[r + 2] * z + m[r + 3]) * by
      made[at + row] = value
      turned[at + row] = m[r] * a + m[r + 1] * b + m[r + 2] * c
      if (value < low[row]) low[row] = value
      if (value > high[row]) high[row] = value
    }
  }
  return { ...solid, points: made, looks: turned, low, high }
}

/** Where a bone begins, from the matrix that leads into its space. */
function placeOf(m) {
  const [x, y, z] = [m[12], m[13], m[14]], scale = m[0] ** 2 + m[1] ** 2 + m[2] ** 2 || 1
  return [-(m[0] * x + m[1] * y + m[2] * z) / scale, -(m[4] * x + m[5] * y + m[6] * z) / scale, -(m[8] * x + m[9] * y + m[10] * z) / scale]
}

const joined = (a, b) => [0, 4, 8].flatMap(r => [0, 1, 2, 3].map(c => a[r] * b[c] + a[r + 1] * b[c + 4] + a[r + 2] * b[c + 8] + (c === 3 ? a[r + 3] : 0)))
