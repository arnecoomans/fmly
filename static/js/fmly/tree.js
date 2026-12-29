/*
 * tree.js - the family tree (people/templates/people/family_tree.html).
 *
 * Reads the graph people/tree.py built (#family-tree-data), lays it out
 * with ELK (static/js/elkjs, loaded before this as window.ELK) and draws
 * it as SVG: couples side by side with a line between them, children
 * hanging from between their parents on curved lines, end points stacked
 * in a block. Pan by dragging, zoom with the wheel or the buttons; find
 * someone by name; point at a person to light up their lines; click to
 * open their page (a box links only when the viewer may open it).
 *
 * Portraits load lazily: only for boxes on screen, and only once zoomed
 * in far enough to see a face - a zoomed-out tree would otherwise ask
 * for a hundred thumbnails at once.
 */
const NS = 'http://www.w3.org/2000/svg';
const PORTRAIT_ZOOM = 0.45;

const canvas = document.getElementById('family-tree');
const data = JSON.parse(document.getElementById('family-tree-data').textContent);
const { box_w: W, box_h: H, leaf_h: LH } = data.sizes;

function el(tag, attrs, parent) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, value);
  if (parent) parent.appendChild(node);
  return node;
}

// ELK gives a spline as start, then control points in threes.
function curve(points) {
  const p = points.map(([x, y]) => `${x},${y}`);
  if (points.length >= 4 && (points.length - 1) % 3 === 0) return `M${p[0]}C${p.slice(1).join(' ')}`;
  return `M${p.join('L')}`;
}

function draw(layout) {
  canvas.textContent = '';
  const svg = el('svg', { class: 'family-tree__svg', role: 'img', 'aria-label': document.title }, canvas);
  const viewport = el('g', {}, svg);
  const frames = el('g', {}, viewport), lines = el('g', {}, viewport), boxes = el('g', {}, viewport);
  const people = data.people, position = {}, boxById = {}, lineEls = [], fitted = [];

  // Boxes - and the stacks' backgrounds behind them.
  for (const node of layout.children) {
    const members = data.blocks[node.id] || [];
    if (node.id[0] === 's') {
      el('rect', { class: 'family-tree__stack', x: node.x - 6, y: node.y - 6, width: node.width + 12, height: node.height + 12, rx: 10 }, frames);
    }
    for (const member of members) {
      const person = people[member.id];
      const x = node.x + member.dx, y = node.y + member.dy, h = member.leaf ? LH : H;
      position[member.id] = { x, y, h, person };
      const holder = person.url ? el('a', { href: person.url, class: 'family-tree__link' }, boxes) : boxes;
      const g = el('g', {
        class: `family-tree__box family-tree__box--line-${person.line} family-tree__box--${person.gender}${person.url ? '' : ' is-unlinked'}`,
        transform: `translate(${x},${y})`, 'data-id': member.id,
      }, holder);
      el('title', {}, g).textContent = person.name + (person.years ? ` (${person.years})` : '');
      el('rect', { width: W, height: h, rx: 8 }, g);
      const r = member.leaf ? 14 : 17, cx = 8 + r, cy = h / 2;
      el('circle', { class: `family-tree__avatar family-tree__avatar--${person.gender}`, cx, cy, r }, g);
      const initials = el('text', { class: 'family-tree__initials', x: cx, y: cy + 4, 'text-anchor': 'middle' }, g);
      initials.textContent = person.initials;
      if (person.portrait) {
        const clip = `clip-${member.id}`;
        el('circle', { cx, cy, r }, el('clipPath', { id: clip }, g));
        g._portrait = el('image', { x: cx - r, y: cy - r, width: 2 * r, height: 2 * r, 'clip-path': `url(#${clip})`, preserveAspectRatio: 'xMidYMid slice' }, g);
        g._portraitUrl = person.portrait;
      }
      const tx = cx + r + 8;
      const name = el('text', { class: 'family-tree__name', x: tx, y: member.leaf ? 19 : 22 }, g);
      name.textContent = person.short;
      fitted.push([name, W - tx - 8]);
      const meta = el('text', { class: 'family-tree__years', x: tx, y: member.leaf ? 34 : 39 }, g);
      const symbol = person.gender === 'm' ? '♂' : person.gender === 'f' ? '♀' : '';
      if (symbol) {
        const s = el('tspan', { class: `family-tree__gender family-tree__gender--${person.gender}` }, meta);
        s.textContent = symbol + ' ';
        el('title', {}, s).textContent = person.gender === 'm' ? canvas.dataset.male : canvas.dataset.female;
      }
      meta.appendChild(document.createTextNode(person.years));
      boxById[member.id] = g;
    }
  }

  // Names that don't fit their box are shortened - measured, not counted
  // (the SVG is in the document now, so text has a width).
  for (const [text, room] of fitted) {
    if (text.getComputedTextLength() <= room) continue;
    let value = text.textContent;
    while (value.length > 3 && text.getComputedTextLength() > room) {
      value = value.slice(0, -1);
      text.textContent = value.trimEnd() + '…';
    }
  }

  // Partners: a line between the two boxes.
  for (const [a, b] of data.couples) {
    const left = position[a].x < position[b].x ? position[a] : position[b];
    const right = left === position[a] ? position[b] : position[a];
    const line = el('path', { class: 'family-tree__line family-tree__line--partner', d: `M${left.x + W},${left.y + H / 2}H${right.x}` }, lines);
    lineEls.push([[a, b], line, 'partner']);
  }
  // Parents to children (or to a stack).
  for (const edge of layout.edges) {
    const points = edge.sections.flatMap(s => [s.startPoint, ...(s.bendPoints || []), s.endPoint]).map(p => [Math.round(p.x), Math.round(p.y)]);
    const line = el('path', { class: 'family-tree__line', d: curve(points) }, lines);
    lineEls.push([data.edge_people[edge.id], line, 'child']);
  }

  // Pan & zoom.
  let x = 0, y = 0, k = 1;
  const width = layout.width, height = layout.height;
  let pending = false;
  function apply() {
    viewport.setAttribute('transform', `translate(${x},${y}) scale(${k})`);
    if (!pending) { pending = true; requestAnimationFrame(() => { pending = false; loadPortraits(); }); }
  }
  function loadPortraits() {
    if (k < PORTRAIT_ZOOM) return;
    const view = svg.getBoundingClientRect();
    for (const g of Object.values(boxById)) {
      if (!g._portrait || g._loaded) continue;
      const p = position[g.dataset.id];
      const sx = x + p.x * k, sy = y + p.y * k;
      if (sx + W * k < 0 || sy + H * k < 0 || sx > view.width || sy > view.height) continue;
      g._portrait.setAttribute('href', g._portraitUrl);
      g._loaded = true;
    }
  }
  function fit() {
    const view = svg.getBoundingClientRect();
    k = Math.min(view.width / (width + 40), view.height / (height + 40), 1);
    x = (view.width - width * k) / 2; y = 20 * k;
    apply();
  }
  function zoomAt(factor, cx, cy) {
    const nk = Math.min(2.5, Math.max(0.03, k * factor));
    x = cx - (cx - x) * (nk / k); y = cy - (cy - y) * (nk / k); k = nk;
    apply();
  }
  function centre(id, zoom = 1) {
    const p = position[id], view = svg.getBoundingClientRect();
    if (!p) return;
    k = zoom; x = view.width / 2 - (p.x + W / 2) * k; y = view.height / 2 - (p.y + H / 2) * k;
    apply();
  }
  svg.addEventListener('wheel', e => {
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  let drag = null, moved = false;
  svg.addEventListener('pointerdown', e => { drag = [e.clientX - x, e.clientY - y, e.clientX, e.clientY]; moved = false; });
  window.addEventListener('pointermove', e => {
    if (!drag) return;
    if (Math.abs(e.clientX - drag[2]) + Math.abs(e.clientY - drag[3]) > 4) moved = true;
    if (moved) { x = e.clientX - drag[0]; y = e.clientY - drag[1]; apply(); svg.classList.add('is-dragging'); }
  });
  window.addEventListener('pointerup', () => { drag = null; svg.classList.remove('is-dragging'); });
  // A drag that ends on a box isn't a click on its link.
  svg.addEventListener('click', e => { if (moved) { e.preventDefault(); e.stopPropagation(); } }, true);
  document.querySelectorAll('[data-tree-zoom]').forEach(button => button.addEventListener('click', () => {
    const r = svg.getBoundingClientRect();
    if (button.dataset.treeZoom === 'fit') fit();
    else zoomAt(button.dataset.treeZoom === 'in' ? 1.4 : 1 / 1.4, r.width / 2, r.height / 2);
  }));

  // Point at someone: their lines light up, the rest fades.
  function highlight(id) {
    svg.classList.toggle('is-tracing', id != null);
    for (const [who, line] of lineEls) {
      const on = id != null && who.includes(id);
      line.classList.toggle('is-on', on);
      if (on) line.parentNode.appendChild(line);
    }
  }
  svg.addEventListener('pointerover', e => {
    const g = e.target.closest('.family-tree__box');
    highlight(g ? Number(g.dataset.id) : null);
  });

  // Find by name: every match marked, the first centred.
  const find = document.getElementById('family-tree-find');
  find?.addEventListener('input', () => {
    const q = find.value.trim().toLowerCase();
    let first = null;
    for (const [id, g] of Object.entries(boxById)) {
      const person = people[id];
      const hit = q.length > 1 && (person.name + ' ' + person.short).toLowerCase().includes(q);
      g.classList.toggle('is-found', hit);
      if (hit && first === null) first = id;
    }
    if (first !== null) centre(first, Math.max(k, 0.8));
  });

  // A path between two people - only among the people in this tree, so it
  // never runs through someone this viewer can't see. Blood first, as
  // people/lineage.py: a step up or down costs 1, a marriage MARRIAGE - so
  // a marriage is only taken where there's no blood line, and as few as
  // possible (Dijkstra; a few hundred people, no heap needed).
  const MARRIAGE = 1000;
  const links = {};
  const link = (a, b, kind) => { (links[a] = links[a] || []).push([b, kind]); };
  for (const [child, parentIds] of Object.entries(data.parents)) {
    for (const parent of parentIds) { link(Number(child), parent, 'up'); link(parent, Number(child), 'down'); }
  }
  for (const [a, b] of data.couples) { link(a, b, 'partner'); link(b, a, 'partner'); }

  // A blood line goes up to a common ancestor, then only down. Up again
  // after going down - through a child to its other parent - is changing
  // family, as a marriage is: it costs MARRIAGE too, and starts a new
  // blood line. So the search walks states (person, gone down yet).
  function findPath(from, to) {
    const key = (id, down) => `${id}:${down ? 1 : 0}`;
    const start = key(from, false);
    const cost = { [start]: 0 }, back = {}, done = new Set();
    let end = null;
    while (true) {
      let current = null;
      for (const [state, c] of Object.entries(cost)) if (!done.has(state) && (current === null || c < cost[current])) current = state;
      if (current === null) return null;
      const [id, wentDown] = current.split(':').map(Number);
      if (id === to) { end = current; break; }
      done.add(current);
      for (const [next, kind] of links[id] || []) {
        const switching = kind === 'partner' || (kind === 'up' && wentDown);
        const state = key(next, kind === 'down');
        const c = cost[current] + (switching ? MARRIAGE : 1);
        if (cost[state] === undefined || c < cost[state]) { cost[state] = c; back[state] = [current, kind]; }
      }
    }
    const steps = [[to, null]];
    for (let state = end; state !== start; state = back[state][0]) steps.unshift([Number(back[state][0].split(':')[0]), back[state][1]]);
    return steps;   // [[person, kind of the step to the next], ...]
  }

  const pathFrom = document.getElementById('family-tree-path-from');
  const pathTo = document.getElementById('family-tree-path-to');
  const pathClear = document.getElementById('family-tree-path-clear');
  const pathResult = document.getElementById('family-tree-path-result');
  // The names to choose from: "Abraham Coomans (1841–1897)" - the years
  // tell two of the same name apart.
  const labelOf = id => people[id].short + (people[id].years ? ` (${people[id].years})` : '');
  const byLabel = {};
  const options = document.getElementById('family-tree-names');
  for (const id of Object.keys(people).sort((a, b) => labelOf(a).localeCompare(labelOf(b)))) {
    byLabel[labelOf(id)] = Number(id);
    const option = document.createElement('option');
    option.value = labelOf(id);
    options.appendChild(option);
  }
  if (canvas.dataset.me && people[canvas.dataset.me]) pathFrom.value = labelOf(canvas.dataset.me);

  function clearPath() {
    svg.classList.remove('is-pathing');
    svg.querySelectorAll('.is-path').forEach(node => node.classList.remove('is-path'));
    pathResult.hidden = true;
    pathClear.hidden = !(pathFrom.value || pathTo.value);
  }
  function showPath() {
    clearPath();
    const from = byLabel[pathFrom.value.trim()], to = byLabel[pathTo.value.trim()];
    if (from === undefined || to === undefined || from === to) return;
    const steps = findPath(from, to);
    pathResult.hidden = false;
    pathResult.textContent = '';
    if (!steps) { pathResult.textContent = pathResult.dataset.none; return; }
    svg.classList.add('is-pathing');
    // Where the path turns - up to a common ancestor, then down - the
    // ancestor's partner belongs to it too when they're the other parent
    // on both sides (full siblings via father and mother), as
    // people/lineage.py's `top`: the pair is the common ancestor.
    const alsoTop = {};
    for (let i = 1; i + 1 < steps.length; i++) {
      if (steps[i - 1][1] !== 'up' || steps[i][1] !== 'down') continue;
      const top = steps[i][0], before = steps[i - 1][0], after = steps[i + 1][0];
      const shared = (data.parents[before] || []).filter(p => p !== top && (data.parents[after] || []).includes(p));
      if (shared.length) alsoTop[top] = shared[0];
    }
    const onPath = new Set([...steps.map(([id]) => id), ...Object.values(alsoTop)]);
    onPath.forEach(id => boxById[id]?.classList.add('is-path'));
    for (const [top, partner] of Object.entries(alsoTop)) {
      for (const [who, line, lineKind] of lineEls) {
        if (lineKind === 'partner' && who.includes(Number(top)) && who.includes(partner)) { line.classList.add('is-path'); line.parentNode.appendChild(line); }
      }
    }
    // The lines between consecutive people: their partner line, or the
    // parent-to-child line that has both.
    for (let i = 0; i + 1 < steps.length; i++) {
      const a = steps[i][0], b = steps[i + 1][0], kind = steps[i][1] === 'partner' ? 'partner' : 'child';
      for (const [who, line, lineKind] of lineEls) {
        if (lineKind === kind && who.includes(a) && who.includes(b)) { line.classList.add('is-path'); line.parentNode.appendChild(line); }
      }
    }
    // In words: Bert ↑ Pieter ↓ ... - with a link per person to centre on them.
    const symbol = { up: '↑', down: '↓', partner: '⚭' };
    steps.forEach(([id, kind], i) => {
      const name = document.createElement('a');
      name.href = '#'; name.textContent = people[id].short;
      name.addEventListener('click', e => { e.preventDefault(); centre(id, Math.max(k, 0.8)); });
      pathResult.appendChild(name);
      if (alsoTop[id] !== undefined) {
        const partner = alsoTop[id], other = document.createElement('a');
        other.href = '#'; other.textContent = people[partner].short;
        other.addEventListener('click', e => { e.preventDefault(); centre(partner, Math.max(k, 0.8)); });
        pathResult.appendChild(document.createTextNode(' & '));
        pathResult.appendChild(other);
      }
      if (kind) pathResult.appendChild(document.createTextNode(` ${symbol[kind]} `));
    });
    const count = steps.length - 1;
    pathResult.appendChild(document.createTextNode(` · ${count === 1 ? pathResult.dataset.stepsOne : pathResult.dataset.steps.replace('{n}', count)}`));
    // Zoom to show the whole path.
    const xs = steps.map(([id]) => position[id].x), ys = steps.map(([id]) => position[id].y);
    const view = svg.getBoundingClientRect();
    const left = Math.min(...xs) - 40, right = Math.max(...xs) + W + 40, top = Math.min(...ys) - 40, bottom = Math.max(...ys) + H + 40;
    k = Math.min(1, view.width / (right - left), view.height / (bottom - top));
    x = (view.width - (right - left) * k) / 2 - left * k; y = (view.height - (bottom - top) * k) / 2 - top * k;
    apply();
  }
  pathFrom.addEventListener('change', showPath);
  pathTo.addEventListener('change', showPath);
  pathFrom.addEventListener('input', () => { if (byLabel[pathFrom.value.trim()] !== undefined) showPath(); else clearPath(); });
  pathTo.addEventListener('input', () => { if (byLabel[pathTo.value.trim()] !== undefined) showPath(); else clearPath(); });
  pathClear.addEventListener('click', () => { pathFrom.value = ''; pathTo.value = ''; clearPath(); pathFrom.focus(); });

  // ?person=<token>: open on them.
  const focus = canvas.dataset.focus;
  const target = focus && Object.values(people).find(p => p.token === focus);
  if (target) { centre(target.id, 1); boxById[target.id].classList.add('is-found'); }
  else fit();
}

const ELKClass = window.ELK;
if (!ELKClass) {
  canvas.querySelector('.family-tree__status').textContent = canvas.dataset.failed;
} else {
  new ELKClass().layout(data.graph).then(draw).catch(error => {
    console.error(error);
    canvas.querySelector('.family-tree__status').textContent = canvas.dataset.failed;
  });
}
