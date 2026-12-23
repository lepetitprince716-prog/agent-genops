/** The one rule for colour, for the graphics card. `grade/rule.py` says the same for the finished picture; `grade/test_grade.py` holds them together. */
const RULE = `#version 300 es
precision highp float;
precision highp sampler3D;
uniform sampler2D picture, place;
uniform sampler3D table;
uniform vec3 lamp, low, high;
uniform vec2 tones[3];
uniform float exposure, contrast, saturation, amount, brightest, size;
uniform bool moves, placed;
in vec2 at;
out vec4 colour;

const mat3 TO_LMS = mat3(0.4122214708, 0.2119034982, 0.0883024619, 0.5363325363, 0.6806995451, 0.2817188376, 0.0514459929, 0.1073969566, 0.6299787005);
const mat3 TO_LAB = mat3(0.2104542553, 1.9779984951, 0.0259040371, 0.7936177850, -2.4285922050, 0.7827717662, -0.0040720468, 0.4505937099, -0.8086757660);
const mat3 FROM_LMS = mat3(4.0767416621, -1.2684380046, -0.0041960863, -3.3077115913, 2.6097574011, -0.7034186147, 0.2309699292, -0.3413193965, 1.7076147010);
const mat3 FROM_LAB = mat3(1.0, 1.0, 1.0, 0.3963377774, -0.1055613458, -0.0894841775, 0.2158037573, -0.0638541728, -1.2914855480);
const float GREY = 0.55, FADED = 0.75, KNEE = 0.8, FULL = 0.1;

vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 encoded(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 1e-9), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
vec3 cones(vec3 light) { return pow(max(TO_LMS * light, 1e-12), vec3(1.0 / 3.0)); }
vec3 shown(vec3 lab) { vec3 cone = FROM_LAB * lab; return FROM_LMS * (cone * cone * cone); }
float least(vec3 c) { return min(c.r, min(c.g, c.b)); }
float most(vec3 c) { return max(c.r, max(c.g, c.b)); }
float soft(float value, float knee) {
  float room = max(1.0 - knee, 1e-6), over = max(value - knee, 0.0) / room;
  return value > knee ? knee + room * over / (1.0 + over) : value;
}

vec3 moved(vec3 cone) {
  vec3 lab = TO_LAB * (cone * lamp);
  float tone = max(lab.x, 0.0);
  vec2 hue = lab.yz;
  if (exposure > 0.0) {
    float stops = exp2(exposure / 3.0), room = 1.0 + (pow(stops, 4.0) - 1.0) * pow(tone, 4.0);
    hue *= stops * pow(room, -0.75);
    tone = stops * tone / pow(room, 0.25);
  } else {
    tone *= exp2(exposure / 3.0);
    hue *= exp2(exposure / 3.0);
  }
  if (contrast > 0.0) {
    float power = exp2(0.85 * contrast);
    float after = tone < GREY ? GREY * pow(tone / GREY, power) : 1.0 - (1.0 - GREY) * pow(clamp(1.0 - tone, 0.0, 1.0 - GREY) / (1.0 - GREY), power);
    hue *= sqrt(after / max(tone, 1e-4));
    tone = after;
  } else {
    float share = 1.0 + 0.5 * contrast;
    tone = FADED + (tone - FADED) * share;
    hue *= sqrt(share);
  }
  hue *= saturation > 0.0 ? 1.0 + saturation / (1.0 + dot(hue, hue) / 0.04) : 1.0 + saturation;
  float dark = 1.0 - smoothstep(0.2, 0.6, tone), bright = smoothstep(0.6, 0.95, tone);
  hue += FULL * (dark * tones[0] + (1.0 - dark - bright) * tones[1] + bright * tones[2]);
  return vec3(tone, hue);
}

float filled(vec3 lab) {
  float lower = 0.0, upper = 1.0 / KNEE;
  for (int n = 0; n < 12; n++) {
    float middle = (lower + upper) / 2.0;
    if (least(shown(vec3(lab.x, lab.yz * middle))) >= 0.0) lower = middle; else upper = middle;
  }
  return 1.0 / max(upper, 1e-3);
}

vec3 within(vec3 made, vec3 before, float mostBefore) {
  if (least(shown(vec3(made.x, made.yz / KNEE))) < 0.0) {
    float now = filled(made);
    made.yz *= soft(now, max(filled(before), KNEE)) / max(now, 1e-6);
  }
  vec3 seen = max(shown(made), 0.0);
  float top = most(seen), lower = top / pow(1.0 + (1.0 - pow(brightest, -4.0)) * pow(top, 4.0), 0.25);
  return clamp(seen * soft(lower, max(mostBefore, 0.9)) / max(top, 1e-6), 0.0, 1.0);
}

vec3 graded(vec3 c) {
  vec3 light = linear(c), cone = cones(light);
  vec3 made = moves ? encoded(within(moved(cone), TO_LAB * cone, most(light))) : c;
  if (amount <= 0.0) return made;
  vec3 spot = clamp((made - low) / (high - low), 0.0, 1.0);
  return mix(made, clamp(texture(table, (spot * (size - 1.0) + 0.5) / size).rgb, 0.0, 1.0), amount);
}

void main() {
  vec4 seen = texture(picture, at);
  float share = placed ? texture(place, at).r : 1.0;
  vec3 straight = seen.a > 0.0 ? seen.rgb : vec3(0.0);
  colour = vec4(mix(straight, graded(straight), share) * seen.a, seen.a);
}`

const CORNERS = `#version 300 es
in vec2 corner;
out vec2 at;
void main() { at = vec2(corner.x, 1.0 - corner.y); gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0); }`

const TO_LAB = [[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]]
const FROM_LAB = [[1, 0.3963377774, 0.2158037573], [1, -0.1055613458, -0.0638541728], [1, -0.0894841775, -1.2914855480]]
const FROM_LMS = [[4.0767416621, -3.3077115913, 0.2309699292], [-1.2684380046, 2.6097574011, -0.3413193965], [-0.0041960863, -0.7034186147, 1.7076147010]]
const FULL = .1, WARM = [.2, .98], MAGENTA = [.95, -.312], GREY = .55, FADED = .75
const by = (way, colour) => way.map(row => row[0] * colour[0] + row[1] * colour[1] + row[2] * colour[2])
const smooth = (low, high, value) => { const share = Math.min(Math.max((value - low) / (high - low), 0), 1); return share * share * (3 - 2 * share) }

export const TONES = ['shadows', 'midtones', 'highlights']
export const RULERS = ['exposure', 'contrast', 'warmth', 'tint', 'saturation']
export const rests = said => [...RULERS, ...TONES.map(tone => `${tone}_strength`)].every(name => !said[name])

const pulls = said => TONES.map(tone => { const turn = (said[`${tone}_hue`] ?? 0) * Math.PI / 180, far = said[`${tone}_strength`] ?? 0; return [far * Math.cos(turn), far * Math.sin(turn)] })
const castOf = said => by(FROM_LAB, [1, ...[0, 1].map(axis => FULL * ((said.warmth ?? 0) * WARM[axis] + (said.tint ?? 0) * MAGENTA[axis]))])

/** How bright the brightest channel of white becomes, so that all of the picture can make room for it. */
function brightestOf(said, cast, tones) {
  let [tone, ...hue] = by(TO_LAB, cast)
  const { exposure = 0, contrast = 0, saturation = 0 } = said, stops = 2 ** (exposure / 3), scale = by => { hue = hue.map(value => value * by) }
  if (exposure > 0) {
    const room = 1 + (stops ** 4 - 1) * tone ** 4
    scale(stops * room ** -.75)
    tone = stops * tone / room ** .25
  } else { tone *= stops; scale(stops) }
  if (contrast > 0) {
    const power = 2 ** (.85 * contrast), after = tone < GREY ? GREY * (tone / GREY) ** power : 1 - (1 - GREY) * (Math.min(Math.max(1 - tone, 0), 1 - GREY) / (1 - GREY)) ** power
    scale(Math.sqrt(after / Math.max(tone, 1e-4)))
    tone = after
  } else { tone = FADED + (tone - FADED) * (1 + .5 * contrast); scale(Math.sqrt(1 + .5 * contrast)) }
  scale(saturation > 0 ? 1 + saturation / (1 + (hue[0] ** 2 + hue[1] ** 2) / .04) : 1 + saturation)
  const dark = 1 - smooth(.2, .6, tone), bright = smooth(.6, .95, tone)
  hue = hue.map((value, axis) => value + FULL * (dark * tones[0][axis] + (1 - dark - bright) * tones[1][axis] + bright * tones[2][axis]))
  return Math.max(1, ...by(FROM_LMS, by(FROM_LAB, [tone, ...hue]).map(value => value ** 3)))
}

/** A picture in other colours on a canvas. Throws when this browser cannot draw it. */
export class Graded {
  #gl
  #places = {}
  #size = 2

  constructor(canvas) {
    const gl = this.#gl = canvas.getContext('webgl2', { alpha: true, antialias: false, preserveDrawingBuffer: true })
    if (!gl) throw new Error('no WebGL')
    const program = gl.createProgram()
    for (const [kind, text] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, RULE]]) {
      const shader = gl.createShader(kind)
      gl.shaderSource(shader, text)
      gl.compileShader(shader)
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) || 'the shader was refused')
      gl.attachShader(program, shader)
    }
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program) || 'the shader was refused')
    gl.useProgram(program)
    for (const name of ['picture', 'place', 'table', 'lamp', 'low', 'high', 'tones', 'exposure', 'contrast', 'saturation', 'amount', 'brightest', 'size', 'moves', 'placed']) this.#places[name] = gl.getUniformLocation(program, name)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW)
    const corner = gl.getAttribLocation(program, 'corner')
    gl.enableVertexAttribArray(corner)
    gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
    ;['picture', 'place', 'table'].forEach((name, unit) => gl.uniform1i(this.#places[name], unit))
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE)
    this.place(null)
    this.cube(null)
  }

  /** An image, a canvas, or a film as it stands at this moment. */
  picture(image) {
    const gl = this.#gl, film = image instanceof HTMLVideoElement
    this.#texture(0, gl.TEXTURE_2D, film ? gl.LINEAR : gl.LINEAR_MIPMAP_LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image)
    if (!film) gl.generateMipmap(gl.TEXTURE_2D)
  }

  /** A grey picture that says how much of the new colours each spot takes, or nothing for all of it. */
  place(image) {
    const gl = this.#gl
    this.#texture(1, gl.TEXTURE_2D, gl.LINEAR)
    if (image) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image)
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 255]))
    gl.uniform1i(this.#places.placed, image ? 1 : 0)
  }

  /** `values` are the colours of a table in the order of a `.cube`, four half floats each. */
  cube(given) {
    const gl = this.#gl, { size, values, low, high } = given ?? { size: 2, values: new Uint16Array(32), low: [0, 0, 0], high: [1, 1, 1] }
    this.#texture(2, gl.TEXTURE_3D, gl.LINEAR)
    gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA16F, size, size, size, 0, gl.RGBA, gl.HALF_FLOAT, values)
    gl.uniform1f(this.#places.size, size)
    gl.uniform3fv(this.#places.low, low)
    gl.uniform3fv(this.#places.high, high)
    this.#size = given ? size : 0
  }

  /** A browser keeps only so many of these, and lets go of the oldest. */
  close() { this.#gl.getExtension('WEBGL_lose_context')?.loseContext() }

  draw(said, amount = 1) {
    const gl = this.#gl, { width, height } = gl.canvas, at = this.#places, cast = castOf(said), tones = pulls(said)
    gl.viewport(0, 0, width, height)
    for (const name of ['exposure', 'contrast', 'saturation']) gl.uniform1f(at[name], said[name] ?? 0)
    gl.uniform3fv(at.lamp, cast)
    gl.uniform2fv(at.tones, tones.flat())
    gl.uniform1f(at.brightest, brightestOf(said, cast, tones))
    gl.uniform1f(at.amount, this.#size ? amount : 0)
    gl.uniform1i(at.moves, rests(said) ? 0 : 1)
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
  }

  #texture(unit, kind, small) {
    const gl = this.#gl, known = this.#places[`texture${unit}`] ??= gl.createTexture()
    gl.activeTexture(gl.TEXTURE0 + unit)
    gl.bindTexture(kind, known)
    gl.texParameteri(kind, gl.TEXTURE_MIN_FILTER, small)
    gl.texParameteri(kind, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T, gl.TEXTURE_WRAP_R]) gl.texParameteri(kind, side, gl.CLAMP_TO_EDGE)
  }
}
