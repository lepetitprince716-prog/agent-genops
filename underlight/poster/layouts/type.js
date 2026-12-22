const scene = JSON.parse(document.getElementById("scene").textContent);
const W = scene.width, H = scene.height, u = Math.min(W, H) / 100;
const portrait = H >= W * 0.95;
const el = name => document.querySelector(`[data-word="${name}"]`);
const has = name => el(name).dataset.text !== "";

const OPENING = /^[（《「『【〈〔“‘(\[]+$/;
const JOINS_PREVIOUS = /^(?:[のとにをはがでへもやかなよねら的了着地们吗呢吧啊]|[^\p{L}\p{N}])+$/u;
const CONNECTIVE = /^[のとにをはがでへもや的与和之在]$/;
const UNIT = /(?<=\d)([年月日号時时])/;

function split(text) {
  const parts = [];
  let glue = false;
  for (const { segment } of new Intl.Segmenter(scene.lang, { granularity: "word" }).segment(text)) {
    if (parts.length && (glue || segment.trim() === "" || (JOINS_PREVIOUS.test(segment) && !OPENING.test(segment)) || (/^[年月日号時时]/.test(segment) && /\d$/.test(parts.at(-1).at(-1)))
      || (/^\d/.test(segment) && /[年月]$/.test(parts.at(-1).at(-1))))) {
      parts.at(-1).push(segment);
    } else {
      parts.push([segment]);
    }
    glue = OPENING.test(segment);
  }
  return parts;
}

function chunk(part, small) {
  const node = document.createElement("span");
  for (const word of part.flatMap(word => small ? word.split(UNIT).filter(Boolean) : [word])) {
    const piece = document.createElement("span");
    piece.textContent = word;
    if (small && (CONNECTIVE.test(word) || (/^[年月日号時时]$/.test(word) && node.childNodes.length))) piece.className = "small";
    node.append(piece);
  }
  return node;
}

function upright(node) {
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  for (const text of texts) {
    const pieces = text.data.split(/((?<![\d.])\d{1,2}(?![\d.])|[!?！？]{2})/);
    if (pieces.length < 2) continue;
    text.replaceWith(...pieces.filter(Boolean).map((piece, index) => {
      if (!/^(\d{1,2}|[!?！？]{2})$/.test(piece)) return piece;
      const box = document.createElement("span");
      box.className = "upright";
      box.textContent = piece.replace(/！/g, "!").replace(/？/g, "?");
      return box;
    }));
  }
}

function balance(row, count) {
  const sizes = row.map(x => x.size), n = sizes.length;
  const pause = row.map(x => /[，。、！？：；,.!?…\s]$/.test(x.part.join("")));
  const total = [0];
  for (const size of sizes) total.push(total.at(-1) + size);
  const rough = (total[n] / count) ** 3 * 0.8;
  const best = Array.from({ length: count + 1 }, () => Array(n + 1).fill([Infinity, 0]));
  best[0][0] = [0, 0];
  for (let k = 1; k <= count; k++)
    for (let end = k; end <= n; end++)
      for (let start = k - 1; start < end; start++) {
        const cost = best[k - 1][start][0] + (total[end] - total[start]) ** 3 + (end === n || pause[end - 1] ? 0 : rough);
        if (cost < best[k][end][0]) best[k][end] = [cost, start];
      }
  const cuts = [];
  for (let k = count, end = n; k > 0; k--) {
    cuts.unshift([best[k][end][1], end]);
    end = best[k][end][1];
  }
  return cuts;
}

const measured = new Map();

function measure(node, vertical, small) {
  const key = `${node.dataset.word}|${vertical}|${small}`;
  if (measured.has(key)) return measured.get(key);
  node.style.fontSize = "100px";
  const paragraphs = node.dataset.text.split("\n").map(line => line.trim()).filter(Boolean).map(line =>
    split(line).map(part => {
      const line = document.createElement("span");
      line.className = "line";
      const piece = chunk(part, small);
      if (vertical) upright(piece);
      line.append(piece);
      node.replaceChildren(line);
      const box = line.getBoundingClientRect();
      return { part, size: (vertical ? box.height : box.width) / 100 };
    }));
  measured.set(key, paragraphs);
  return paragraphs;
}

function fit(name, { inline, block, cap, leading = 1.12, vertical = false, small = false, indent = 0, lines = 12, from = 1 }) {
  const node = el(name);
  if (!has(name)) return 0;
  node.style.letterSpacing = "";
  const paragraphs = measure(node, vertical, small);
  const longest = Math.max(...paragraphs.map(p => p.length));
  let chosen = null;
  const forced = paragraphs.length > 1;
  const last = Math.min(longest, forced ? 3 : lines);
  for (let count = Math.min(from, last); count <= last; count++) {
    const rows = paragraphs.flatMap(p =>
      balance(p, Math.min(count, p.length)).map(([a, b]) => p.slice(a, b)));
    const wide = Math.max(...rows.map((row, i) => row.reduce((sum, x) => sum + x.size, 0) + (rows.length > 1 && i % 2 ? indent : 0)));
    const size = Math.min(cap, inline / (wide + 0.04), block / (rows.length * leading));
    const merit = size * (1 - 0.05 * (rows.length - 1));
    if (!chosen || merit > chosen.merit) chosen = { rows, size, merit };
  }
  node.style.fontSize = `${chosen.size}px`;
  node.style.lineHeight = leading;
  node.replaceChildren(...chosen.rows.map((row, index) => {
    const line = document.createElement("span");
    line.className = "line";
    if (index % 2 && indent) line.style.marginInlineStart = `${indent}em`;
    for (const { part } of row) line.append(chunk(part, small));
    if (vertical) upright(line);
    return line;
  }));
  return chosen.size;
}

const channel = v => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const luminance = hex => {
  const [r, g, b] = [1, 3, 5].map(i => channel(parseInt(hex.slice(i, i + 2), 16) / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);

function cells(box) {
  const { columns, rows } = scene.grid, found = [];
  const x0 = Math.max(0, Math.floor(box.left / W * columns)), x1 = Math.min(columns, Math.ceil(box.right / W * columns));
  const y0 = Math.max(0, Math.floor(box.top / H * rows)), y1 = Math.min(rows, Math.ceil(box.bottom / H * rows));
  for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) found.push(y * columns + x);
  return found;
}

function contrast(hex, under, quantile) {
  const ink = luminance(hex), { low, high } = scene.grid;
  const all = under.map(i => Math.min(ratio(ink, low[i]), ratio(ink, high[i]))).sort((a, b) => a - b);
  return all.length ? all[Math.floor(all.length * quantile)] : 1;
}

function glyphs(box) {
  const vertical = box.bottom - box.top > box.right - box.left;
  const length = vertical ? box.bottom - box.top : box.right - box.left;
  const across = vertical ? box.right - box.left : box.bottom - box.top;
  const count = Math.max(1, Math.round(length / across));
  return Array.from({ length: count }, (_, i) => vertical
    ? { left: box.left, right: box.right, top: box.top + i / count * length, bottom: box.top + (i + 1) / count * length }
    : { left: box.left + i / count * length, right: box.left + (i + 1) / count * length, top: box.top, bottom: box.bottom });
}

const weakest = (hex, block) =>
  Math.min(contrast(hex, block.under, 0.12), ...block.glyphs.map(under => contrast(hex, under, 0.2)));

const overlap = (a, b) =>
  Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
  Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
const area = box => (box.right - box.left) * (box.bottom - box.top);
const share = list => list.length ? list.filter(i => scene.grid.cover[i] > 0.12).length / list.length : 0;
const mean = (list, at) => list.length ? list.reduce((sum, i) => sum + at[i], 0) / list.length : 0;

function judge({ behind, keepClear }) {
  const blocks = [...document.querySelectorAll("[data-word]")].filter(node => node.dataset.text !== "").map(node => {
    const lines = [...node.querySelectorAll(".line")];
    const boxes = (lines.length ? lines : [node]).map(line => line.getBoundingClientRect());
    return { node, name: node.dataset.word, boxes, under: [...new Set(boxes.flatMap(cells))],
      glyphs: node.dataset.word === "title" ? boxes.flatMap(glyphs).map(cells) : [] };
  });
  for (const block of blocks)
    if (behind && block.name === "title") {
      const open = block.under.filter(i => scene.grid.cover[i] < 0.5);
      if (open.length) block.under = open;
      block.hidden = block.glyphs.map(under => mean(under, scene.grid.cover));
      block.glyphs = [];
    }
  const need = block => block.name === "title" ? 3 : 4.5;
  const inks = [scene.palette.light, scene.palette.dark];
  const shared = inks.map(ink => {
    const values = blocks.map(block => weakest(ink, block));
    return { ink, values, worst: Math.min(...values.map((v, i) => v / need(blocks[i]))) };
  }).sort((a, b) => b.worst - a.worst)[0];
  blocks.forEach((block, i) => {
    block.ink = shared.ink;
    block.contrast = shared.values[i];
    if (shared.worst < 1)
      for (const ink of inks) {
        const value = weakest(ink, block);
        if (value > block.contrast) Object.assign(block, { ink, contrast: value });
      }
    if (block.node.dataset.accent === "always" || (block.node.dataset.accent === "rescue" && block.contrast < need(block))) {
      const options = scene.palette.accents.map(ink => ({ ink, value: weakest(ink, block) }))
        .filter(option => option.value >= need(block));
      if (options.length) {
        const pick = options.sort((a, b) => Math.abs(luminance(a.ink) - 0.3) - Math.abs(luminance(b.ink) - 0.3))[0];
        Object.assign(block, { ink: pick.ink, contrast: pick.value });
      }
    }
  });

  let cost = 0, broken = false, hidden = 0;
  const focus = scene.focus && {
    left: scene.focus[0] - 2 * u, top: scene.focus[1] - 2 * u, right: scene.focus[2] + 2 * u, bottom: scene.focus[3] + 2 * u,
  };
  for (const block of blocks) {
    const weight = block.name === "title" ? 1 : 0.6;
    cost += weight * 7 * mean(block.under, scene.grid.rough);
    cost += weight * 4 * Math.max(0, Math.log2(need(block) * 1.15 / block.contrast)) ** 1.5;
    if (behind && block.name === "title") {
      hidden = Math.max(...block.hidden);
      for (const part of block.hidden) cost += 24 * Math.max(0, part - 0.3) ** 1.5;
      cost += Math.max(0, 0.12 - hidden) * 12;
    } else {
      if (keepClear) for (const under of block.glyphs) cost += 6 * mean(under, scene.grid.cover);
      cost += block.name === "title" ? 4.5 * mean(block.under, scene.grid.cover) : 5 * share(block.under);
    }
    for (const box of block.boxes) {
      if (box.left < u || box.top < u || box.right > W - u || box.bottom > H - u) { broken = true; cost += 60; }
      if (focus && !(behind && block.name === "title")) cost += 40 * (overlap(box, focus) > 0) + 40 * overlap(box, focus) / area(box);
      for (const other of blocks) if (other !== block)
        for (const next of other.boxes) if (overlap(box, next) > 0.02 * Math.min(area(box), area(next))) { broken = true; cost += 40; }
    }
  }
  return { cost, blocks, broken, hidden };
}

function paint({ blocks }) {
  for (const { node, ink } of blocks) node.style.color = ink;
}

function arrange(options, place, rules = {}) {
  let best = null;
  for (const option of options) {
    place(option);
    const result = judge(rules);
    const cost = result.cost + (option.cost ?? 0);
    if (!best || cost < best.cost) best = { cost, option };
  }
  place(best.option);
  const result = judge(rules);
  paint(result);
  const focus = scene.focus && { left: scene.focus[0], top: scene.focus[1], right: scene.focus[2], bottom: scene.focus[3] };
  return {
    option: best.option,
    broken: result.broken,
    hidden: result.hidden,
    blocks: result.blocks.map(({ name, ink, contrast, boxes, node }) => ({
      name, ink, contrast, size: parseFloat(getComputedStyle(node).fontSize),
      box: [Math.min(...boxes.map(b => b.left)), Math.min(...boxes.map(b => b.top)),
            Math.max(...boxes.map(b => b.right)), Math.max(...boxes.map(b => b.bottom))],
      onFocus: Boolean(focus && !(rules.behind && name === "title") && boxes.some(box => overlap(box, focus) > 0)),
    })),
  };
}

const cross = lists => Object.entries(lists).reduce(
  (all, [key, values]) => all.flatMap(item => values.map(value => ({ ...item, [key]: value }))), [{}]);
const sizes = [1, 0.88, 0.76, 0.65, 0.55, 0.45, 0.36];
const shrinkCost = s => ({ s, cost: 2.2 * Math.log2(1 / s) });

async function start(build) {
  await Promise.all([...document.fonts].map(font => font.load()));
  for (const node of document.querySelectorAll("[data-word]")) {
    node.dataset.text = node.textContent.trim();
    node.hidden = !node.dataset.text;
  }
  return build();
}
