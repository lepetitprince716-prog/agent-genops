import { less, turn } from './math.js'
import { lampWay, view, zoomOf } from './setting.js'

/** The grey picture as the node draws it (`stage/pictures.py`), quick enough to follow the hand. The light is the same rule; change both. */
const NEAR = 0.08, FAR = 220, SHADOW = 1024, OPEN_FLOOR = 0.67
/** A colour of the page as red, green and blue from 0 to 1. */
const ofTheme = (name, else_) => {
  const said = globalThis.document && getComputedStyle(document.documentElement).getPropertyValue(name).trim(), colour = /^#[0-9a-f]{6}$/i.test(said) ? said : else_
  return [1, 3, 5].map(at => parseInt(colour.slice(at, at + 2), 16) / 255)
}
const RULE = `
vec3 stageLight(vec3 look, float open, float floorHere, float ahead, float toUs, vec3 dye) {
  float turned = clamp(dot(look, lamp), 0., 1.), above = .5 + .5 * look.y;
  float light = (.2 + .16 * (1. - strong)) * (.55 + .75 * above) + (.35 + .65 * strong) * turned * open + .3 * toUs / (1. + pow(ahead / 2.2, 2.)) * (1. - floorHere);
  vec3 lit = pow(clamp(light * dye, 0., 1.), vec3(1. / 1.6));
  float sky = .5 + .12 * strong, air = exp(-max(ahead - 8., 0.) / 22.);
  return mix(vec3(sky), lit, air);
}`
const VERTEX = `#version 300 es
layout(location=0) in vec3 place; layout(location=1) in vec3 look; layout(location=2) in vec2 mark;
uniform mat4 toPicture; uniform mat3 frame; uniform vec3 foot;
out vec3 at, turnedLook; out vec2 spot;
void main() { spot = mark; at = frame * place + foot; turnedLook = frame * look; gl_Position = toPicture * vec4(at, 1.); }`
const FRAGMENT = `#version 300 es
precision highp float; precision highp sampler2DShadow;
in vec3 at, turnedLook; in vec2 spot; out vec4 colour;
uniform vec3 lamp, eye, ahead, ground, touched; uniform float strong, floorHere, grounded, picked, moved, bare, painted, bumpy, glossy; uniform sampler2D dye, bumps, shine; uniform mat4 toLamp; uniform sampler2DShadow shade;
${RULE}
float open(vec3 place) {
  vec3 p = (toLamp * vec4(place, 1.)).xyz * .5 + .5;
  if (any(lessThan(p.xy, vec2(.003))) || any(greaterThan(p.xy, vec2(.997))) || p.z > 1.) return 1.;
  float sum = 0.;
  for (int n = 0; n < 8; n++) { float a = float(n) * 2.399963, r = sqrt((float(n) + .5) / 8.) * SPREAD; sum += texture(shade, vec3(p.xy + vec2(cos(a), sin(a)) * r, p.z)); }
  return sum / 8.;
}
/** The small creases, laid along the skin by how the picture runs over it. */
vec3 creased(vec3 look) {
  vec3 one = dFdx(at), two = dFdy(at); vec2 u = dFdx(spot), v = dFdy(spot);
  vec3 a = cross(two, look), b = cross(look, one), t = a * u.x + b * v.x, s = a * u.y + b * v.y;
  float by = max(dot(t, t), dot(s, s));
  if (by <= 0.) return look;
  vec3 bump = texture(bumps, spot).xyz * 2. - 1.;
  by = inversesqrt(by);
  return normalize(t * by * bump.x - s * by * bump.y + look * bump.z);
}
void main() {
  vec3 look = normalize(turnedLook), way = at - eye;
  if (floorHere < .5 && dot(look, way) > 0.) look = -look;
  float far = dot(way, ahead);
  if (floorHere > .5 && far > 60.) discard;
  float lamplit = bare > .5 ? 1. : open(at + look * max(.012, REACH / length(vec3(toLamp[0][0], toLamp[1][0], toLamp[2][0]))));
  vec3 own = vec3(mix(.8, .62, floorHere)), dyed = own;
  if (painted > .5) { dyed = texture(dye, spot).rgb; own = pow(dyed, vec3(1.6)); if (bumpy > .5) look = creased(look); }
  vec3 shown = stageLight(look, lamplit, floorHere, far, abs(dot(look, normalize(way))), own);
  if (glossy > .5) {
    vec2 how = texture(shine, spot).gb; float smooth_ = 1. - how.x;
    float glint = pow(max(dot(reflect(normalize(way), look), lamp), 0.), mix(6., 120., smooth_ * smooth_));
    shown += glint * smooth_ * smooth_ * lamplit * (.35 + .65 * strong) * mix(vec3(.55), dyed * 1.4, how.y);
  }
  if (floorHere * grounded > .5) shown = ground * min(shown.r / OPEN + (1. - exp(-max(far - 8., 0.) / 22.)) * (1. - (.5 + .12 * strong) / OPEN), 1.);
  float rim = 1. - abs(dot(look, normalize(way)));
  colour = vec4(mix(shown, mix(vec3(1.), touched, moved), picked * (.16 + .7 * rim * rim)), 1.);
}`.replace('SPREAD', (1.6 / SHADOW).toFixed(6)).replace('REACH', (5.2 / SHADOW).toFixed(6)).replaceAll('OPEN', OPEN_FLOOR.toFixed(3))
const DARK = `#version 300 es
precision mediump float; void main() {}`

export function drawer(canvas, setting) {
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false, preserveDrawingBuffer: false })
  return gl ? new Drawn(gl, canvas, setting) : new Flat(canvas, setting)
}

class Drawn {
  constructor(gl, canvas, setting) {
    Object.assign(this, { gl, canvas, setting, held: new WeakMap(), pictures: new WeakMap() })
    this.main = program(gl, VERTEX, FRAGMENT)
    this.dark = program(gl, VERTEX, DARK)
    this.floor = this.#buffer({ points: new Float32Array([-1, 0, -1, -1, 0, 1, 1, 0, 1, 1, 0, -1]), looks: new Float32Array([0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0]), faces: new Uint16Array([0, 1, 2, 0, 2, 3]) })
    this.shade = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D, this.shade)
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SHADOW, SHADOW)
    for (const [name, value] of [[gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, name, value)
    this.under = gl.createFramebuffer()
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.under)
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, this.shade, 0)
    gl.enable(gl.DEPTH_TEST)
  }

  /** `picked` is the name of what glows, in the colour of the person once a hand has changed it (`own`). `bare` leaves out the floor and the shadows, for the small pictures. `painted` shows solid things in their own colours, `ground` is the colour of floor and air, red, green, blue from 0 to 1. */
  draw(stage, placed, picked = '', { own = false, bare = false, box, painted = false, ground = null } = {}) {
    const { gl } = this, [x, y, width, height] = box ?? [0, 0, this.canvas.width, this.canvas.height]
    const eyes = view(stage.camera), lamp = lampWay(stage.lamp), toLamp = bare ? IDENTITY : lampView(placed, lamp, this.setting)
    const skins = placed.map(one => [one, this.#buffer(one.figure ?? this.setting.shape(one.thing))])
    if (!bare) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.under)
      gl.viewport(0, 0, SHADOW, SHADOW)
      gl.clear(gl.DEPTH_BUFFER_BIT)
      gl.useProgram(this.dark.program)
      gl.uniformMatrix4fv(this.dark.at('toPicture'), false, toLamp)
      for (const [one, buffer] of skins) this.#skin(this.dark, one, buffer)
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null)
    gl.viewport(x, y, width, height)
    gl.enable(gl.SCISSOR_TEST)
    gl.scissor(x, y, width, height)
    const sky = bare ? null : 0.5 + 0.12 * stage.lamp.strength
    gl.clearColor(...bare ? ofTheme('--press', '#DCEAE6') : ground ?? [sky, sky, sky], 1)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    const { program, at } = this.main
    gl.useProgram(program)
    gl.activeTexture(gl.TEXTURE0)
    gl.bindTexture(gl.TEXTURE_2D, this.shade)
    ;['shade', 'dye', 'bumps', 'shine'].forEach((name, unit) => gl.uniform1i(at(name), unit))
    gl.uniformMatrix4fv(at('toPicture'), false, camera(stage, eyes))
    gl.uniformMatrix4fv(at('toLamp'), false, toLamp)
    gl.uniform3fv(at('lamp'), lamp)
    gl.uniform3fv(at('eye'), eyes.eye)
    gl.uniform3fv(at('ahead'), eyes.ahead)
    gl.uniform1f(at('strong'), stage.lamp.strength)
    gl.uniform1f(at('moved'), Number(own))
    gl.uniform3f(at('touched'), ...ofTheme('--you', '#FFD84A'))
    gl.uniform1f(at('bare'), Number(bare))
    gl.uniform1f(at('grounded'), Number(Boolean(ground)))
    gl.uniform3fv(at('ground'), ground ?? [0, 0, 0])
    gl.uniform1f(at('floorHere'), 0)
    for (const [one, buffer] of skins) {
      gl.uniform1f(at('picked'), Number(Boolean(picked) && one.thing.name === picked))
      this.#paint(at, painted ? buffer : {})
      this.#skin(this.main, one, buffer)
    }
    this.#paint(at, {})
    if (!bare) {
      gl.uniform1f(at('floorHere'), 1)
      gl.uniform1f(at('picked'), 0)
      this.#skin(this.main, { frame: [100, 0, 0, 0, 1, 0, 0, 0, 100], foot: [eyes.eye[0], 0, eyes.eye[2]] }, this.floor)
    }
    gl.disable(gl.SCISSOR_TEST)
  }

  #paint(at, { dye, bumps, shine }) {
    const { gl } = this
    for (const [name, picture, unit] of [['painted', dye, 1], ['bumpy', bumps, 2], ['glossy', shine, 3]]) {
      gl.uniform1f(at(name), Number(Boolean(picture)))
      gl.activeTexture(gl.TEXTURE0 + unit)
      gl.bindTexture(gl.TEXTURE_2D, picture ?? null)
    }
    gl.activeTexture(gl.TEXTURE0)
  }

  #picture(image) {
    if (!image) return null
    const known = this.pictures.get(image)
    if (known) return known
    const { gl } = this, made = gl.createTexture(), most = gl.getExtension('EXT_texture_filter_anisotropic')
    gl.bindTexture(gl.TEXTURE_2D, made)
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB8, gl.RGB, gl.UNSIGNED_BYTE, image)
    gl.generateMipmap(gl.TEXTURE_2D)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    if (most) gl.texParameterf(gl.TEXTURE_2D, most.TEXTURE_MAX_ANISOTROPY_EXT, 8)
    this.pictures.set(image, made)
    return made
  }

  #skin({ at }, { frame, foot }, { array, count, wide }) {
    const { gl } = this
    gl.uniformMatrix3fv(at('frame'), true, frame)
    gl.uniform3fv(at('foot'), foot)
    gl.bindVertexArray(array)
    gl.drawElements(gl.TRIANGLES, count, wide ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, 0)
  }

  #buffer(skin) {
    const known = this.held.get(skin)
    if (known) return known
    const { gl } = this, array = gl.createVertexArray()
    gl.bindVertexArray(array)
    for (const [where, values, each] of [[0, skin.points, 3], [1, skin.looks ?? smooth(skin), 3], ...skin.spots ? [[2, skin.spots, 2]] : []]) {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
      gl.bufferData(gl.ARRAY_BUFFER, values, gl.STATIC_DRAW)
      gl.enableVertexAttribArray(where)
      gl.vertexAttribPointer(where, each, gl.FLOAT, false, 0, 0)
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, skin.faces, gl.STATIC_DRAW)
    const made = { array, count: skin.faces.length, wide: skin.faces.BYTES_PER_ELEMENT === 4 }
    for (const name of ['dye', 'bumps', 'shine']) made[name] = this.#picture(skin[name])
    this.held.set(skin, made)
    return made
  }

  away() { this.gl.getExtension('WEBGL_lose_context')?.loseContext() }
}

/** For a browser without WebGL: every face filled from far to near, without shadows. */
export class Flat {
  constructor(canvas, setting) { Object.assign(this, { canvas, setting, pen: canvas.getContext('2d') }) }

  draw(stage, placed, picked = '', { own = false, bare = false, box } = {}) {
    const { pen, canvas } = this, [left, low, width, height] = box ?? [0, 0, canvas.width, canvas.height], top = canvas.height - low - height
    const eyes = view(stage.camera), lamp = lampWay(stage.lamp), zoom = zoomOf(stage) * width / stage.size[0], strong = stage.lamp.strength
    const tone = (look, ground, far) => {
      const light = (.2 + .16 * (1 - strong)) * (.55 + .75 * (.5 + .5 * look[1])) + (.35 + .65 * strong) * Math.max(0, look[0] * lamp[0] + look[1] * lamp[1] + look[2] * lamp[2])
      const air = Math.exp(-Math.max(far - 8, 0) / 22)
      return 255 * (Math.min(1, light * ground) ** (1 / 1.6) * air + (.5 + .12 * strong) * (1 - air))
    }
    pen.save()
    pen.beginPath(); pen.rect(left, top, width, height); pen.clip()
    pen.fillStyle = bare ? `rgb(${ofTheme('--press', '#DCEAE6').map(part => Math.round(part * 255))})` : `rgb(${Array(3).fill(255 * (.5 + .12 * strong))})`
    pen.fillRect(left, top, width, height)
    const horizon = top + height / 2 + eyes.ahead[1] / Math.hypot(eyes.ahead[0], eyes.ahead[2]) * zoom
    if (!bare && horizon < top + height) { pen.fillStyle = `rgb(${Array(3).fill(tone([0, 1, 0], .62, 5))})`; pen.fillRect(left, Math.max(horizon, top), width, height) }
    const faces = []
    for (const one of placed) {
      const { points, faces: corners } = one.figure ?? this.setting.shape(one.thing), seen = [], there = []
      for (let n = 0; n < points.length; n += 3) {
        const place = turn(one.frame, [points[n], points[n + 1], points[n + 2]]).map((value, axis) => value + one.foot[axis]), off = less(place, eyes.eye)
        there.push(place)
        seen.push(['right', 'up', 'ahead'].map(name => off[0] * eyes[name][0] + off[1] * eyes[name][1] + off[2] * eyes[name][2]))
      }
      for (let n = 0; n < corners.length; n += 3) {
        const abc = [corners[n], corners[n + 1], corners[n + 2]]
        if (abc.some(k => seen[k][2] < NEAR)) continue
        const [a, b, c] = abc.map(k => there[k]), u = less(b, a), v = less(c, a)
        const look = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], size = Math.hypot(...look) || 1, way = less(a, eyes.eye)
        if (look[0] * way[0] + look[1] * way[1] + look[2] * way[2] > 0) continue
        faces.push([abc.reduce((sum, k) => sum + seen[k][2], 0), abc.map(k => [left + width / 2 + seen[k][0] / seen[k][2] * zoom, top + height / 2 - seen[k][1] / seen[k][2] * zoom]), look.map(value => value / size), Boolean(picked) && one.thing.name === picked])
      }
    }
    for (const [far, corners, look, glows] of faces.sort((a, b) => b[0] - a[0])) {
      const value = tone(look, .8, far / 3)
      pen.fillStyle = pen.strokeStyle = glows ? `rgb(${(own ? ofTheme('--you', '#FFD84A') : [1, 1, 1]).map(part => value * .7 + Math.round(part * 76.4)).join(' ')})` : `rgb(${value} ${value} ${value})`
      pen.beginPath()
      corners.forEach(([x, y], n) => n ? pen.lineTo(x, y) : pen.moveTo(x, y))
      pen.closePath(); pen.fill(); pen.stroke()
    }
    pen.restore()
  }

  away() {}
}

const IDENTITY = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])

function camera(stage, { eye, right, up, ahead }) {
  const zoom = zoomOf(stage), x = 2 * zoom / stage.size[0], y = 2 * zoom / stage.size[1], a = (FAR + NEAR) / (FAR - NEAR), b = -2 * FAR * NEAR / (FAR - NEAR)
  const off = way => -(way[0] * eye[0] + way[1] * eye[1] + way[2] * eye[2]), far = off(ahead)
  return new Float32Array([right[0] * x, up[0] * y, ahead[0] * a, ahead[0], right[1] * x, up[1] * y, ahead[1] * a, ahead[1], right[2] * x, up[2] * y, ahead[2] * a, ahead[2], off(right) * x, off(up) * y, far * a + b, far])
}

function lampView(placed, way, setting) {
  const long = Math.hypot(way[2], way[0]) || 1, right = [way[2] / long, 0, -way[0] / long]
  const up = [way[1] * right[2] - way[2] * right[1], way[2] * right[0] - way[0] * right[2], way[0] * right[1] - way[1] * right[0]]
  const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity]
  for (const one of placed) {
    const { points } = one.figure ?? setting.shape(one.thing), step = one.figure ? 21 : Math.max(1, Math.floor(points.length / 6000)) * 3
    for (let n = 0; n < points.length; n += step) {
      const place = turn(one.frame, [points[n], points[n + 1], points[n + 2]])
      ;[right, up, way].forEach((axis, k) => { const value = axis[0] * (place[0] + one.foot[0]) + axis[1] * (place[1] + one.foot[1]) + axis[2] * (place[2] + one.foot[2]); low[k] = Math.min(low[k], value); high[k] = Math.max(high[k], value) })
    }
  }
  if (!placed.length) return IDENTITY
  const reach = Math.max(high[0] - low[0], high[1] - low[1], 1) / 2 * 1.08, deep = Math.max((high[2] - low[2]) / 2 * 1.1, 0.5) * 4
  const middle = low.map((value, k) => (value + high[k]) / 2)
  return new Float32Array([right[0] / reach, up[0] / reach, -way[0] / deep, 0, right[1] / reach, up[1] / reach, -way[1] / deep, 0, right[2] / reach, up[2] / reach, -way[2] / deep, 0, -middle[0] / reach, -middle[1] / reach, middle[2] / deep - 0.001, 1])
}

function smooth({ points, faces }) {
  const looks = new Float32Array(points.length)
  for (let n = 0; n < faces.length; n += 3) {
    const [a, b, c] = [faces[n] * 3, faces[n + 1] * 3, faces[n + 2] * 3]
    const ux = points[b] - points[a], uy = points[b + 1] - points[a + 1], uz = points[b + 2] - points[a + 2], vx = points[c] - points[a], vy = points[c + 1] - points[a + 1], vz = points[c + 2] - points[a + 2]
    const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx
    for (const k of [a, b, c]) { looks[k] += x; looks[k + 1] += y; looks[k + 2] += z }
  }
  return looks
}

function program(gl, ...sources) {
  const made = gl.createProgram()
  sources.forEach((source, n) => {
    const shader = gl.createShader(n ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(made, shader)
  })
  gl.linkProgram(made)
  if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(made) || 'the shaders of the stage do not link')
  const known = {}
  return { program: made, at: name => known[name] ??= gl.getUniformLocation(made, name) }
}
