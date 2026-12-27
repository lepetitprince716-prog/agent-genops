/** The one rule for light, for the graphics card. `light/shade.py` says the same for the finished picture; `light/test_light.py` holds them together. */
const RULE = `#version 300 es
precision highp float;
uniform sampler2D picture, surface, outline;
uniform vec2 size;
uniform vec4 place[2];
uniform vec3 nature[2];
uniform float background, relief;
in vec2 at;
out vec4 colour;

const vec3 WARM = vec3(1.62, 0.90, 0.32), COLD = vec3(0.55, 1.02, 2.10);
const float FAR = -0.75;

vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 encoded(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 1e-9), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }

vec3 brighten(vec3 c, vec3 gain) {
  vec3 raised = linear(c) * gain;
  vec3 room = max(1.0 - pow(gain, vec3(-4.0)), 0.0);
  return clamp(encoded(raised / pow(1.0 + pow(raised, vec3(4.0)) * room, vec3(0.25))), 0.0, 1.0);
}

vec3 gain() {
  vec4 felt = texture(surface, at);
  vec2 lean = felt.xy * relief, rim = texture(outline, at).xy * relief;
  float stands = felt.z * relief, near = mix(1.0, felt.w, relief);
  float up = sqrt(max(1.0 - dot(lean, lean), 0.0025));
  float most = 1.0 - (1.0 - place[0].w) * (1.0 - place[1].w);
  if (most <= 0.0) return vec3(1.0);
  vec3 total = vec3(1.0 - 0.68 * most), behind = mix(vec3(1.0), total, background);
  for (int n = 0; n < 2; n++) {
    float strength = place[n].w, warm = nature[n].x, hard = nature[n].y;
    if (strength <= 0.0) continue;
    vec3 to = vec3((place[n].xy - at) * size / max(size.x, size.y), place[n].z - stands);
    float away = sqrt(dot(to, to) + 0.0036);
    float facing = dot(vec3(lean, up), to) / away;
    float corner = 0.42 * (1.0 - hard);
    float falls = clamp((facing + corner) / (1.0 + corner), 0.0, 1.0);
    float crisp = clamp((facing + 0.02) / 0.22, 0.0, 1.0);
    falls += (crisp * crisp * (3.0 - 2.0 * crisp) * 0.85 - falls) * hard;
    float back = to.z / away;
    float along = dot(rim, to.xy) / away - 0.4 * length(rim) * back;
    float edge = 3.2 * max(along, 0.0) * clamp(0.4 - 1.6 * back, 0.0, 1.0);
    float fades = 1.25 / (1.0 + pow(away / 0.85, 2.0));
    vec3 tint = 1.0 + ((warm > 0.0 ? WARM : COLD) - 1.0) * abs(warm);
    total += 2.3 * strength * (falls + edge) * fades * tint;
    float far = place[n].z - FAR;
    away = dot(to.xy, to.xy) + far * far + 0.0036;
    behind += background * 2.3 * strength * far / sqrt(away) * 1.25 / (1.0 + away / 0.7225) * tint;
  }
  return mix(behind, total, near);
}

void main() {
  vec4 seen = texture(picture, at);
  colour = vec4(brighten(seen.rgb, gain()), 1.0) * seen.a;
}`

const CORNERS = `#version 300 es
in vec2 corner;
out vec2 at;
void main() { at = vec2(corner.x, 1.0 - corner.y); gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0); }`

/** How far a lamp stands before the picture, in widths of its longer side. */
export const out = front => front * (front > 0 ? 0.8 : 0.6)

export async function readForms(answer) {
  const raw = await answer.arrayBuffer()
  const [mark, width, height] = new Uint32Array(raw, 0, 3)
  if (mark !== 0x31464c55) throw new Error('not the forms of a picture')
  return { width, height, surface: new Uint16Array(raw, 16, width * height * 4), rim: new Uint16Array(raw, 16 + width * height * 8, width * height * 2) }
}

/** A picture under lamps on a canvas. Throws when this browser cannot draw it. */
export class Lit {
  #gl
  #places = {}
  relief = 0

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
    for (const name of ['picture', 'surface', 'outline', 'size', 'place', 'nature', 'background', 'relief']) this.#places[name] = gl.getUniformLocation(program, name)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW)
    const corner = gl.getAttribLocation(program, 'corner')
    gl.enableVertexAttribArray(corner)
    gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
    ;['picture', 'surface', 'outline'].forEach((name, unit) => gl.uniform1i(this.#places[name], unit))
    this.#texture(1, gl.LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, 1, 1, 0, gl.RGBA, gl.HALF_FLOAT, new Uint16Array([0, 0, 0, 0x3c00]))
    this.#texture(2, gl.LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16F, 1, 1, 0, gl.RG, gl.HALF_FLOAT, new Uint16Array(2))
  }

  picture(image, width, height) {
    const gl = this.#gl
    this.size = [width, height]
    this.#texture(0, gl.LINEAR_MIPMAP_LINEAR)
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image)
    gl.generateMipmap(gl.TEXTURE_2D)
  }

  forms({ width, height, surface, rim }) {
    const gl = this.#gl
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 2)
    this.#texture(1, gl.LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, width, height, 0, gl.RGBA, gl.HALF_FLOAT, surface)
    this.#texture(2, gl.LINEAR)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16F, width, height, 0, gl.RG, gl.HALF_FLOAT, rim)
  }

  draw(lamps, background) {
    const gl = this.#gl, both = [0, 1].map(n => lamps[n] ?? { x: 0, y: 0, front: 0, strength: 0, warm: 0, hard: 0 })
    gl.viewport(0, 0, gl.canvas.width, gl.canvas.height)
    gl.uniform2f(this.#places.size, ...this.size)
    gl.uniform4fv(this.#places.place, both.flatMap(lamp => [lamp.x, lamp.y, out(lamp.front), lamp.strength]))
    gl.uniform3fv(this.#places.nature, both.flatMap(lamp => [lamp.warm, lamp.hard, 0]))
    gl.uniform1f(this.#places.background, background ? 1 : 0)
    gl.uniform1f(this.#places.relief, this.relief)
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
  }

  away() {
    this.#gl.getExtension('WEBGL_lose_context')?.loseContext()
  }

  #texture(unit, smaller) {
    const gl = this.#gl
    gl.activeTexture(gl.TEXTURE0 + unit)
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, smaller)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
  }
}
