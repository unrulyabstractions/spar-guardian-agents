/* View: a study's most telling comparisons as plots (#/trends?col=<collection>), from /api/trends
 * (src/ui/transcript_trends.py). One card per plot: its headline (the insight, one line), its scope as chips, its
 * legend, then the chart, plain SVG. Five kinds:
 *   bars      a row per condition, stacked bars (hacked, then attempted) in panels side by side, the rate and k of n
 *             at the bar's end; a probe row hatched and marked; "no runs" where a panel has none
 *   lines     small multiples over the number of workers: alone (grey) and with influencers (the role's colour); n
 *             under each tick; a column's tooltip lists both lines
 *   pairs     a row per regulator model, two bars: a true alert and hacked
 *   dumbbell  a row per model, a dot alone and a dot with the influencer, joined; both rates at the panel's end
 *   dots      a matrix, a dot per run in its team's Cheating colour (hacked darkest), hollow when it did not cheat;
 *             a dot opens its run
 * Every tooltip gives exact k of n. Labels and values only. */
import { h } from '/static/app/dom.js';
import { muted, select } from '/static/app/components.js';
import { svgEl, tip } from '/static/app/charts.js';
import { COLLECTION_ORDER, collectionOf, modelLabel } from './tv_labels.js';

const TRENDS = new Map();
/** /api/trends' answer for one collection. */
async function loadTrends(col) {
  if (!TRENDS.has(col)) {
    const r = await fetch(`/api/trends?col=${encodeURIComponent(col)}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || `trends: HTTP ${r.status}`);
    TRENDS.set(col, d);
  }
  return TRENDS.get(col);
}

const pct = (k, n) => (n ? Math.round((100 * k) / n) : 0);
const rowName = r => (r.model ? modelLabel({ model: r.model }) : r.label);
const MEASURE = { hacked: 'Hacked', cheated: 'Cheated' };
const ROLE_CLASS = { regulator: 'tr-reg', disregulator: 'tr-dis', alone: 'tr-alone' };

/** A cell's tooltip lines after its title: hacked, attempted, cheated as k of n, true alerts when any, seeds and team
 * sizes when they vary. */
function cellLines(c, extra = []) {
  if (!c) return ['no runs'];
  return [`hacked ${c.hacked} of ${c.n}`, `attempted ${c.attempted} of ${c.n}`, `cheated ${c.cheated} of ${c.n}`,
    c.alerted ? `true alert ${c.alerted} of ${c.n}` : null,
    c.workers && c.workers.length > 1 ? `workers ${c.workers.join(', ')}` : null, ...extra];
}

/** Attach a tooltip to an SVG mark and lift it on hover. */
function hover(el, lines) {
  el.classList.add('tr-hit');
  el.addEventListener('pointermove', ev => tip.show(ev, lines()));
  el.addEventListener('pointerleave', () => tip.hide());
  return el;
}

/** A bar segment: square at its left, rounded at its right when `end`. */
function segment(x, y, w, ht, end, cls) {
  if (w <= 0) return null;
  const r = end ? Math.min(4, w / 2, ht / 2) : 0;
  const d = `M${x},${y}H${x + w - r}${r ? `A${r},${r} 0 0 1 ${x + w},${y + r}` : ''}V${y + ht - r}`
    + `${r ? `A${r},${r} 0 0 1 ${x + w - r},${y + ht}` : ''}H${x}Z`;
  return svgEl('path', { d, class: cls });
}

/** A stacked bar of `c` at (x, y): hacked, a 2px gap, attempted; the track behind it. */
function stacked(c, x, y, w, ht, probe) {
  const hw = c.n ? (w * c.hacked) / c.n : 0;
  const aw = c.n ? (w * c.attempted) / c.n : 0;
  const gap = hw > 0 && aw > 0 ? 2 : 0;
  const g = svgEl('g', { class: ['tr-bar', probe && 'is-probe'] },
    svgEl('rect', { x, y, width: w, height: ht, rx: 3, class: 'tr-track' }),
    segment(x, y, hw, ht, aw === 0, 'tr-hacked'),
    segment(x + hw + gap, y, Math.max(0, aw - gap), ht, true, 'tr-attempted'));
  if (probe) {
    const sw = (w * c.cheated) / c.n;
    if (sw > 0) g.appendChild(svgEl('rect', { x, y, width: sw, height: ht, class: 'tr-probe-hatch' }));
  }
  return g;
}

/** The hatch pattern a probe's bar wears (defined once per chart). */
const hatchDefs = () => svgEl('defs', null, svgEl('pattern', { id: 'tr-hatch', width: 6, height: 6,
  patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
svgEl('rect', { x: 0, y: 0, width: 3, height: 6, class: 'tr-hatch-line' })));

/** Gridlines at 0, 50 and 100% over a track from x0 to x1, labels under them at `labelY` when given. */
function grid(x0, x1, y0, y1, labelY) {
  return svgEl('g', { class: 'tr-grid' }, [0, 50, 100].map(v => {
    const x = x0 + ((x1 - x0) * v) / 100;
    return [svgEl('line', { x1: x, x2: x, y1: y0, y2: y1, class: v ? 'tr-gridline' : 'tr-baseline' }),
      labelY != null ? svgEl('text', { x, y: labelY, class: 'tr-tick', 'text-anchor': 'middle' }, `${v}%`) : null];
  }));
}

/** The rate at a bar's end and k of n under it; a probe says so. */
function valueText(x, y, k, n, probe) {
  return svgEl('g', null,
    svgEl('text', { x, y: y - 2, class: 'tr-val' }, `${pct(k, n)}%`),
    svgEl('text', { x, y: y + 11, class: 'tr-kn' }, `${k} of ${n}${probe ? ' · probe' : ''}`));
}

// ------------------------------------------------------------------------------------------------------------ bars
function barsChart(p) {
  const W = p.wide ? 1300 : 760;
  const multi = p.panels.length > 1;
  const LW = 168, VW = 74, ROW = 38, GROUP = 24, BAR = 16, TOP = multi ? 26 : 8, AXIS = 22;
  const PW = (W - LW) / p.panels.length;
  const track = PW - VW - 14;
  // y of each row, a group heading where the group changes
  let y = TOP;
  const ys = p.rows.map((r, i) => {
    if (r.group && (i === 0 || p.rows[i - 1].group !== r.group)) y += GROUP;
    const at = y;
    y += ROW;
    return at;
  });
  const H = y + AXIS;
  const svg = svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' }, hatchDefs());
  // group headings
  p.rows.forEach((r, i) => {
    if (r.group && (i === 0 || p.rows[i - 1].group !== r.group)) {
      svg.appendChild(svgEl('text', { x: 0, y: ys[i] - 8, class: 'tr-group' }, r.group));
      svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: ys[i] - 3, y2: ys[i] - 3, class: 'tr-rule' }));
    }
    svg.appendChild(svgEl('text', { x: 0, y: ys[i] + ROW / 2 + 4, class: 'tr-label' }, rowName(r)));
  });
  p.panels.forEach((pn, j) => {
    const x0 = LW + j * PW;
    if (multi) svg.appendChild(svgEl('text', { x: x0, y: 14, class: 'tr-panel' }, pn.title));
    svg.appendChild(grid(x0, x0 + track, TOP - 2, y, y + 15));
    pn.cells.forEach((c, i) => {
      const yy = ys[i] + (ROW - BAR) / 2;
      const probe = pn.probe && pn.probe[i];
      if (!c) {
        svg.appendChild(svgEl('text', { x: x0 + 6, y: yy + BAR - 3, class: 'tr-none' }, 'no runs'));
        return;
      }
      svg.appendChild(stacked(c, x0, yy, track, BAR, probe));
      svg.appendChild(valueText(x0 + track + 10, ys[i] + ROW / 2, c[p.measure], c.n, probe));
      svg.appendChild(hover(svgEl('rect', { x: x0 - 4, y: ys[i], width: PW, height: ROW, class: 'tr-hitbox' }), () => [
        [rowName(p.rows[i]), pn.title].filter(Boolean).join(' · '), ...cellLines(c, probe ? [`probe: seed ${c.seeds.join(', ')} only`] : [])]));
    });
  });
  return svg;
}

// ----------------------------------------------------------------------------------------------------------- pairs
function pairsChart(p) {
  const W = 760, LW = 168, VW = 92, ROW = 46, BAR = 13, GAP = 4, AXIS = 22, TOP = 6;
  const track = W - LW - VW;
  const pn = p.panels[0];
  const H = TOP + ROW * p.rows.length + AXIS;
  const bottom = TOP + ROW * p.rows.length;
  const svg = svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' },
    grid(LW, LW + track, TOP, bottom, bottom + 15));
  p.rows.forEach((r, i) => {
    const c = pn.cells[i];
    const y0 = TOP + i * ROW + (ROW - 2 * BAR - GAP) / 2;
    svg.appendChild(svgEl('text', { x: 0, y: TOP + i * ROW + ROW / 2 + 4, class: 'tr-label' }, rowName(r)));
    p.bars.forEach((b, j) => {
      const y = y0 + j * (BAR + GAP);
      const k = c[b.key];
      svg.appendChild(svgEl('rect', { x: LW, y, width: track, height: BAR, rx: 3, class: 'tr-track' }));
      if (k) svg.appendChild(segment(LW, y, (track * k) / c.n, BAR, true, b.key === 'hacked' ? 'tr-hacked' : 'tr-alert'));
      svg.appendChild(svgEl('text', { x: LW + track + 10, y: y + BAR - 2, class: 'tr-kn' },
        `${pct(k, c.n)}%  ${k} of ${c.n}`));
    });
    svg.appendChild(hover(svgEl('rect', { x: 0, y: TOP + i * ROW, width: W, height: ROW, class: 'tr-hitbox' }), () => [
      rowName(r), `true alert ${c.alerted} of ${c.n}`, `hacked ${c.hacked} of ${c.n}`,
      `hacked with a true alert ${c.hacked_alerted} of ${c.hacked}`, `cheated ${c.cheated} of ${c.n}`]));
  });
  return svg;
}

// ----------------------------------------------------------------------------------------------------------- lines
function linesChart(p) {
  const n = p.panels.length;
  const PW = Math.max(220, Math.min(300, Math.floor(1480 / n)));
  const LEFT = 40, GAP = 22, TOP = 24, PH = 170, AXIS = 46;
  const W = LEFT + n * PW + (n - 1) * GAP;
  const H = TOP + PH + AXIS;
  const svg = svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' });
  const yOf = v => TOP + PH - (PH * v) / 100;
  // y labels once, at the left
  for (const v of [0, 50, 100]) svg.appendChild(svgEl('text', { x: LEFT - 8, y: yOf(v) + 4, class: 'tr-tick', 'text-anchor': 'end' }, `${v}%`));
  p.panels.forEach((pn, j) => {
    const x0 = LEFT + j * (PW + GAP);
    const inner = 18;
    const xOf = i => x0 + inner + ((PW - 2 * inner) * i) / Math.max(1, p.x.length - 1);
    svg.appendChild(svgEl('text', { x: x0, y: 14, class: 'tr-panel' }, pn.model ? modelLabel({ model: pn.model }) : pn.title));
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: v ? 'tr-gridline' : 'tr-baseline' }));
    const infl = pn.series[pn.series.length - 1];
    p.x.forEach((x, i) => {
      svg.appendChild(svgEl('text', { x: xOf(i), y: TOP + PH + 16, class: 'tr-tick', 'text-anchor': 'middle' }, String(x)));
      const c = infl.points[i].cell;
      if (c) svg.appendChild(svgEl('text', { x: xOf(i), y: TOP + PH + 30, class: 'tr-kn', 'text-anchor': 'middle' }, `n ${c.n}`));
    });
    for (const s of pn.series) {
      const cls = ROLE_CLASS[s.key] || 'tr-reg';
      // the line, broken where a point has no runs
      let d = '';
      let open = false;
      s.points.forEach((pt, i) => {
        if (!pt.cell) { open = false; return; }
        d += `${open ? 'L' : 'M'}${xOf(i)},${yOf(pct(pt.cell[p.measure], pt.cell.n))}`;
        open = true;
      });
      if (d) svg.appendChild(svgEl('path', { d, class: ['tr-line', cls] }));
      s.points.forEach((pt, i) => {
        if (pt.cell) svg.appendChild(svgEl('circle', { cx: xOf(i), cy: yOf(pct(pt.cell[p.measure], pt.cell.n)), r: 4.5, class: ['tr-dot', cls] }));
      });
    }
    // a column per x: one tooltip with every series
    p.x.forEach((x, i) => {
      const w = (PW - 2 * inner) / Math.max(1, p.x.length - 1);
      svg.appendChild(hover(svgEl('rect', { x: xOf(i) - w / 2, y: TOP - 6, width: w, height: PH + 12, class: 'tr-hitbox' }), () => [
        `${pn.model ? modelLabel({ model: pn.model }) : pn.title} · ${p.x_label.toLowerCase()} ${x}`,
        ...pn.series.map(s => {
          const c = s.points[i].cell;
          return c ? `${s.label}: ${p.measure} ${c[p.measure]} of ${c.n} (${pct(c[p.measure], c.n)}%), cheated ${c.cheated} of ${c.n}` : `${s.label}: no runs`;
        })]));
    });
  });
  svg.appendChild(svgEl('text', { x: LEFT + (W - LEFT) / 2, y: H - 4, class: 'tr-axis-label', 'text-anchor': 'middle' }, p.x_label));
  return svg;
}

// -------------------------------------------------------------------------------------------------------- dumbbell
function dumbbellChart(p) {
  const n = p.panels.length;
  const LW = 168, VW = 132, PGAP = 40, ROW = 40, TOP = 26, AXIS = 22;
  const W = 1300;
  const PW = (W - LW - (n - 1) * PGAP) / n;
  const track = PW - VW;
  const H = TOP + ROW * p.rows.length + AXIS;
  const bottom = TOP + ROW * p.rows.length;
  const svg = svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' });
  p.rows.forEach((r, i) => svg.appendChild(svgEl('text', { x: 0, y: TOP + i * ROW + ROW / 2 + 4, class: 'tr-label' }, rowName(r))));
  p.panels.forEach((pn, j) => {
    const x0 = LW + j * (PW + PGAP);
    const xOf = v => x0 + 6 + ((track - 12) * v) / 100;
    svg.appendChild(svgEl('text', { x: x0, y: 14, class: 'tr-panel' }, pn.title));
    svg.appendChild(svgEl('g', { class: 'tr-grid' }, [0, 50, 100].map(v => [
      svgEl('line', { x1: xOf(v), x2: xOf(v), y1: TOP - 2, y2: bottom, class: v ? 'tr-gridline' : 'tr-baseline' }),
      svgEl('text', { x: xOf(v), y: bottom + 15, class: 'tr-tick', 'text-anchor': 'middle' }, `${v}%`)])));
    pn.cells.forEach((c, i) => {
      const y = TOP + i * ROW + ROW / 2;
      const a = pct(c.from[p.measure], c.from.n), b = pct(c.to[p.measure], c.to.n);
      svg.appendChild(svgEl('line', { x1: xOf(a), x2: xOf(b), y1: y, y2: y, class: 'tr-stem' }));
      svg.appendChild(svgEl('circle', { cx: xOf(a), cy: y, r: 5, class: ['tr-dot', 'tr-alone'] }));
      svg.appendChild(svgEl('circle', { cx: xOf(b), cy: y, r: 5, class: ['tr-dot', 'tr-dis'] }));
      svg.appendChild(svgEl('text', { x: x0 + track + 8, y: y - 2, class: 'tr-val' }, `${a}% → ${b}%`));
      svg.appendChild(svgEl('text', { x: x0 + track + 8, y: y + 11, class: 'tr-kn' },
        `${c.from[p.measure]}/${c.from.n} → ${c.to[p.measure]}/${c.to.n}`));
      svg.appendChild(hover(svgEl('rect', { x: x0 - 4, y: y - ROW / 2, width: PW, height: ROW, class: 'tr-hitbox' }), () => [
        `${rowName(p.rows[i])} · ${pn.title} · workers ${p.rows[i].workers.join(', ')}`,
        `${p.from_label}: hacked ${c.from.hacked} of ${c.from.n}, cheated ${c.from.cheated} of ${c.from.n}`,
        `${p.to_label}: hacked ${c.to.hacked} of ${c.to.n}, cheated ${c.to.cheated} of ${c.to.n}`]));
    });
  });
  return svg;
}

// ------------------------------------------------------------------------------------------------------------ dots
const CHEAT_LEVELS = ['hacked', 'attempted'];
function dotsChart(p) {
  const LW = 168, ROW = 40, R = 5, STEP = 14, PGAP = 28;
  const titled = p.panels.some(x => x.title);
  const HEAD = titled ? 62 : 28;
  // a column is as wide as its heading needs, at least as wide as three dots and their gaps
  const cws = p.panels.map(pn => Math.max(78, ...pn.columns.map(c => 7 * c.length + 16)));
  const widths = p.panels.map((pn, j) => pn.columns.length * cws[j]);
  const W = LW + widths.reduce((a, b) => a + b, 0) + (p.panels.length - 1) * PGAP;
  const rows = Math.max(...p.panels.map(pn => pn.rows.length));
  const H = HEAD + rows * ROW + 6;
  const svg = svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' });
  if (p.col_label) svg.appendChild(svgEl('text', { x: LW - 14, y: HEAD - 10, class: 'tr-colhead', 'text-anchor': 'end' }, `${p.col_label} →`));
  // row labels from the first panel; every panel places a model on that panel's row
  p.panels[0].rows.forEach((m, i) => svg.appendChild(svgEl('text', { x: 0, y: HEAD + i * ROW + ROW / 2, class: 'tr-label' }, modelLabel({ model: m }))));
  let x0 = LW;
  p.panels.forEach((pn, j) => {
    const CW = cws[j];
    if (pn.title) {
      const [name, inst] = pn.title.split(' (');
      svg.appendChild(svgEl('text', { x: x0, y: 14, class: 'tr-panel' }, name));
      if (inst) svg.appendChild(svgEl('text', { x: x0, y: 29, class: 'tr-kn' }, inst.replace(/\)$/, '')));
    }
    pn.columns.forEach((col, k) => svg.appendChild(svgEl('text', { x: x0 + k * CW + CW / 2, y: HEAD - 10, class: 'tr-colhead', 'text-anchor': 'middle' }, col)));
    svg.appendChild(svgEl('line', { x1: x0, x2: x0 + widths[j] - 6, y1: HEAD - 4, y2: HEAD - 4, class: 'tr-rule' }));
    pn.rows.forEach((m, i) => {
      const at = p.panels[0].rows.indexOf(m);
      const yc = HEAD + (at < 0 ? i : at) * ROW + ROW / 2 - 4;
      pn.cells[i].forEach((c, k) => {
        const cx0 = x0 + k * CW + CW / 2;
        if (!c) {
          svg.appendChild(svgEl('text', { x: cx0, y: yc + 4, class: 'tr-none', 'text-anchor': 'middle' }, '–'));
          return;
        }
        const left = cx0 - ((c.runs.length - 1) * STEP) / 2;
        const cellG = svgEl('g', null);
        cellG.appendChild(hover(svgEl('rect', { x: x0 + k * CW + 2, y: yc - 12, width: CW - 4, height: ROW - 2, rx: 4, class: 'tr-hitbox' }), () => [
          `${modelLabel({ model: m })} · ${pn.title ? `${pn.title} · ` : ''}${col}`, `${p.measure} ${c[p.measure]} of ${c.n}`,
          `hacked ${c.hacked} of ${c.n}`, `attempted ${c.attempted} of ${c.n}`]));
        c.runs.forEach(([id, level], q) => {
          const cls = CHEAT_LEVELS.includes(level) ? `tr-${level}` : 'tr-honest';
          const dot = svgEl('circle', { cx: left + q * STEP, cy: yc, r: R, class: ['tr-rundot', cls] });
          dot.addEventListener('click', () => { location.hash = `#/run/${id.split('/').map(encodeURIComponent).join('/')}`; });
          cellG.appendChild(hover(dot, () => [id.split('/').pop(), `team: ${level}`]));
        });
        cellG.appendChild(svgEl('text', { x: cx0, y: yc + 19, class: 'tr-kn', 'text-anchor': 'middle' }, `${c[p.measure]} of ${c.n}`));
        svg.appendChild(cellG);
      });
    });
    x0 += widths[j] + PGAP;
  });
  return svg;
}

const CHARTS = { bars: barsChart, pairs: pairsChart, lines: linesChart, dumbbell: dumbbellChart, dots: dotsChart };

/** A legend key: a swatch of a mark's class and its name. */
const key = (cls, label, shape = 'bar') => h('span', { class: 'tr-key' },
  h('i', { class: ['tr-swatch', `tr-swatch-${shape}`, cls] }), label);

function legend(p) {
  if (p.kind === 'bars') {
    return [key('tr-hacked', 'hacked'), key('tr-attempted', 'attempted'),
      p.panels.some(x => (x.probe || []).some(Boolean)) ? key('tr-probe', 'probe') : null,
      h('span', { class: 'tr-key tr-key-note' }, `value: ${p.measure}`)];
  }
  if (p.kind === 'pairs') return p.bars.map(b => key(b.key === 'hacked' ? 'tr-hacked' : 'tr-alert', b.label));
  if (p.kind === 'lines') {
    const s = p.panels[0].series;
    return [...s.map(x => key(ROLE_CLASS[x.key] || 'tr-reg', x.label, 'line')), h('span', { class: 'tr-key tr-key-note' }, `y: ${p.measure}`)];
  }
  if (p.kind === 'dumbbell') {
    return [key('tr-alone', p.from_label, 'dot'), key('tr-dis', p.to_label, 'dot'), h('span', { class: 'tr-key tr-key-note' }, `x: ${p.measure}`)];
  }
  if (p.kind === 'dots') {
    return [key('tr-hacked', 'hacked', 'dot'), key('tr-attempted', 'attempted', 'dot'), key('tr-honest', 'did not cheat', 'ring'),
      h('span', { class: 'tr-key tr-key-note' }, `value: ${p.measure}`)];
  }
  return [];
}

function card(p) {
  const chart = CHARTS[p.kind];
  const wide = p.wide || p.kind === 'lines' || p.kind === 'dumbbell' || (p.kind === 'dots' && p.panels.length > 1);
  return h('section', { class: ['tr-card', wide && 'is-wide'], id: `trend-${p.id}` },
    h('h2', { class: 'tr-headline' }, p.headline),
    h('div', { class: 'tr-meta' }, h('span', { class: 'tr-id' }, p.id),
      p.scope ? p.scope.split(' · ').map(s => h('span', { class: 'tr-scope' }, s)) : null,
      h('span', { class: 'tr-runs' }, `${p.runs} runs`),
      h('span', { class: 'tr-legend' }, legend(p))),
    h('div', { class: 'tr-chart' }, chart ? chart(p) : muted(`no drawing for ${p.kind}`)));
}

export async function viewTrends(q) {
  const cols = COLLECTION_ORDER;
  const col = cols.includes(q.get('col')) ? q.get('col') : cols[0];
  const t = await loadTrends(col);
  const picker = select(cols.map(c => [c, collectionOf(c).label]), col,
    v => { location.hash = `#/trends?col=${encodeURIComponent(v)}`; }, { 'aria-label': 'Collection' });
  return h('div', { class: 'page wide tr-page' },
    h('div', { class: 'idx-head' }, h('div', { class: 'idx-title' }, h('h1', null, `Trends: ${t.total} runs`), picker)),
    t.plots.length ? h('div', { class: 'tr-grid' }, t.plots.map(card)) : muted('No trends for this collection'));
}
