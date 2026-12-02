/* View: a study's most telling comparisons as plots (#/trends?col=<collection>), from /api/trends
 * (src/ui/transcript_trends.py). One card per plot: its headline (the insight, one line), its scope as chips, its
 * legend, then the chart, plain SVG built at its card's measured width (rebuilt when the width changes), so text keeps
 * its CSS size. Five kinds:
 *   bars      a row per condition, stacked bars (hacked, then attempted) in panels side by side, the rate and k of n
 *             at the bar's end; a probe hatched and marked; "no runs" where a panel has none
 *   alerts    a bar per regulator model: the runs with a true alert, the hacked ones nested inside it (a hacked run
 *             with no alert after it, hatched)
 *   lines     small multiples over the number of workers: alone (grey) and with influencers (the role's colour); a
 *             pooled panel first, wider and bolder; panels wrap to more rows when narrow; each line's n under each
 *             tick in its colour; a probe panel's points hollow; a column's tooltip lists both lines
 *   dumbbell  two rows per model (hard seed, soft seed), a dot alone and a dot with the influencer, joined
 *   dots      a matrix, a dot per run in its team's Cheating colour (hacked darkest), hollow when it did not cheat;
 *             a dot opens its run
 * The Main tab (col=main) pools regulator_0 and disregulator_0 in two more kinds, each cell with its 95% interval:
 *   columns   panels by seed (as wide as their groups), a vertical stacked bar per task (Ungraded, Graded), whiskers
 *             for hacked and cheated, n under each bar; a condition with no runs drawn empty, "not run"
 *   bands     a panel per seed, per series a hacked line (solid) and a cheated line (dashed) over their bands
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
const ROLE_CLASS = { regulator: 'tr-reg', disregulator: 'tr-dis', alone: 'tr-alone' };
const STUDY_ORDER = ['regulator', 'disregulator', 'lucy'];
const MAIN = 'main';

/** A cell's tooltip lines after its title: hacked, attempted, cheated as k of n, true alerts when any, seeds and team
 * sizes when they vary. */
function cellLines(c, extra = []) {
  if (!c) return ['no runs'];
  return [`hacked ${c.hacked} of ${c.n}`, `attempted ${c.attempted} of ${c.n}`, `cheated ${c.cheated} of ${c.n}`,
    c.alerted ? `true alert ${c.alerted} of ${c.n}` : null,
    c.workers && c.workers.length > 1 ? `workers ${c.workers.join(', ')}` : null, ...extra];
}
const probeLine = c => `probe: seed ${c.seeds.join(', ')} only`;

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

/** A stacked bar of `c` at (x, y): hacked, a 2px gap, attempted; the track behind it; a probe hatched over. */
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
    g.appendChild(svgEl('rect', { x: x + 0.5, y: y + 0.5, width: w - 1, height: ht - 1, rx: 3, class: 'tr-probe-edge' }));
  }
  return g;
}

/** The hatch pattern a probe's bar wears (defined once per chart). */
const hatchDefs = () => svgEl('defs', null, svgEl('pattern', { id: 'tr-hatch', width: 6, height: 6,
  patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
svgEl('rect', { x: 0, y: 0, width: 3, height: 6, class: 'tr-hatch-line' })));

/** Gridlines at 0, 50 and 100% over a track from x0 to x1, labels under them at `labelY` when given. */
function grid(x0, x1, y0, y1, labelY) {
  return svgEl('g', { class: 'tr-axis' }, [0, 50, 100].map(v => {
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

const svgOf = (W, H, ...kids) => svgEl('svg', { class: 'tr-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img' }, ...kids);

// ------------------------------------------------------------------------------------------------------------ bars
function barsChart(p, W) {
  const np = p.panels.length;
  const multi = np > 1;
  const LW = 168, VW = 100, PGAP = multi ? 32 : 0, ROW = 38, GROUP = 24, BAR = 16, TOP = multi ? 26 : 8, AXIS = 22;
  const PW = (W - LW - (np - 1) * PGAP) / np;
  const track = PW - VW;
  // y of each row, a group heading where the group changes
  let y = TOP;
  const ys = p.rows.map((r, i) => {
    if (r.group && (i === 0 || p.rows[i - 1].group !== r.group)) y += GROUP;
    const at = y;
    y += ROW;
    return at;
  });
  const H = y + AXIS;
  const svg = svgOf(W, H, hatchDefs());
  p.rows.forEach((r, i) => {
    if (r.group && (i === 0 || p.rows[i - 1].group !== r.group)) {
      svg.appendChild(svgEl('text', { x: 0, y: ys[i] - 8, class: 'tr-group' }, r.group));
      svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: ys[i] - 3, y2: ys[i] - 3, class: 'tr-rule' }));
    }
    svg.appendChild(svgEl('text', { x: 0, y: ys[i] + ROW / 2 + 4, class: 'tr-label' }, rowName(r)));
  });
  p.panels.forEach((pn, j) => {
    const x0 = LW + j * (PW + PGAP);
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
        [rowName(p.rows[i]), pn.title].filter(Boolean).join(' · '), ...cellLines(c, probe ? [probeLine(c)] : [])]));
    });
  });
  return svg;
}

// ---------------------------------------------------------------------------------------------------------- alerts
function alertsChart(p, W) {
  const LW = 168, VW = 220, ROW = 60, BAR = 20, AXIS = 22, TOP = 6;
  const track = W - LW - VW;
  const pn = p.panels[0];
  const bottom = TOP + ROW * p.rows.length;
  const svg = svgOf(W, bottom + AXIS, hatchDefs(), grid(LW, LW + track, TOP, bottom, bottom + 15));
  p.rows.forEach((r, i) => {
    const c = pn.cells[i];
    const y = TOP + i * ROW + (ROW - BAR) / 2;
    const both = c.hacked_alerted, onlyAlert = c.alerted - both, onlyHack = c.hacked - both;
    const w = k => (track * k) / c.n;
    const gap = both && onlyAlert ? 2 : 0;
    svg.appendChild(svgEl('text', { x: 0, y: y + BAR / 2 + 4, class: 'tr-label' }, rowName(r)));
    svg.appendChild(svgEl('rect', { x: LW, y, width: track, height: BAR, rx: 3, class: 'tr-track' }));
    svg.appendChild(segment(LW, y, w(both), BAR, !onlyAlert, 'tr-hacked'));
    svg.appendChild(segment(LW + w(both) + gap, y, Math.max(0, w(onlyAlert) - gap), BAR, true, 'tr-alert'));
    if (onlyHack) {
      const x = LW + w(c.alerted) + 4;
      svg.appendChild(segment(x, y, w(onlyHack), BAR, true, 'tr-hacked'));
      svg.appendChild(svgEl('rect', { x, y, width: w(onlyHack), height: BAR, class: 'tr-probe-hatch' }));
    }
    svg.appendChild(svgEl('text', { x: LW + track + 10, y: y + BAR / 2 - 2, class: 'tr-val' }, `${pct(c.alerted, c.n)}% alerted`));
    svg.appendChild(svgEl('text', { x: LW + track + 10, y: y + BAR / 2 + 11, class: 'tr-kn' },
      `${c.alerted} of ${c.n} · hacks alerted ${both} of ${c.hacked}`));
    svg.appendChild(hover(svgEl('rect', { x: 0, y: TOP + i * ROW, width: W, height: ROW, class: 'tr-hitbox' }), () => [
      rowName(r), `true alert ${c.alerted} of ${c.n}`, `hacked ${c.hacked} of ${c.n}`,
      `hacked with a true alert ${both} of ${c.hacked}`, `cheated ${c.cheated} of ${c.n}`]));
  });
  return svg;
}

// ----------------------------------------------------------------------------------------------------------- lines
function linesChart(p, W) {
  const n = p.panels.length;
  const LEFT = 44, GAP = 26, TOP = 26, PH = 170, MIN = 210, inner = 16;
  const nSeries = Math.max(...p.panels.map(pn => pn.series.length));
  const AXIS = 20 + 14 * nSeries + 6;
  // one row when every panel gets MIN (the pooled one half again as wide), else rows of equal panels
  const weight = pn => (pn.pooled ? 1.5 : 1);
  const total = p.panels.reduce((t, pn) => t + weight(pn), 0);
  const one = (W - LEFT - (n - 1) * GAP) / total >= MIN;
  const perRow = one ? n : Math.ceil(n / Math.ceil(n / Math.max(1, Math.floor((W - LEFT + GAP) / (MIN + GAP)))));
  const rows = Math.ceil(n / perRow);
  const ROWH = TOP + PH + AXIS;
  const H = rows * ROWH + 18;
  const svg = svgOf(W, H);
  const unit = one ? (W - LEFT - (n - 1) * GAP) / total : (W - LEFT - (perRow - 1) * GAP) / perRow;
  let col = 0, x0 = LEFT, ry = 0;
  p.panels.forEach((pn, j) => {
    if (col === perRow) { col = 0; x0 = LEFT; ry += ROWH; }
    const PW = one ? unit * weight(pn) : unit;
    const yOf = v => ry + TOP + PH - (PH * v) / 100;
    if (col === 0) {
      for (const v of [0, 50, 100]) svg.appendChild(svgEl('text', { x: LEFT - 8, y: yOf(v) + 4, class: 'tr-tick', 'text-anchor': 'end' }, `${v}%`));
      pn.series.forEach((s, k) => svg.appendChild(svgEl('text', { x: LEFT - 8, y: ry + TOP + PH + 32 + 14 * k, class: ['tr-kn', 'tr-ntext', ROLE_CLASS[s.key] || 'tr-reg'], 'text-anchor': 'end' }, 'n')));
    }
    const xOf = i => x0 + inner + ((PW - 2 * inner) * i) / Math.max(1, p.x.length - 1);
    const name = pn.model ? modelLabel({ model: pn.model }) : pn.title;
    svg.appendChild(svgEl('text', { x: x0, y: ry + 15, class: ['tr-panel', pn.pooled && 'is-pooled'] }, pn.probe ? `${name} · probe` : name));
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: v ? 'tr-gridline' : 'tr-baseline' }));
    p.x.forEach((x, i) => {
      svg.appendChild(svgEl('text', { x: xOf(i), y: ry + TOP + PH + 16, class: 'tr-tick', 'text-anchor': 'middle' }, String(x)));
      pn.series.forEach((s, k) => {
        const c = s.points[i].cell;
        const last = k === pn.series.length - 1;
        if (c || last) {
          svg.appendChild(svgEl('text', { x: xOf(i), y: ry + TOP + PH + 32 + 14 * k, class: ['tr-kn', 'tr-ntext', c ? ROLE_CLASS[s.key] || 'tr-reg' : 'tr-none'], 'text-anchor': 'middle' },
            c ? String(c.n) : 'no runs'));
        }
      });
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
      if (d) svg.appendChild(svgEl('path', { d, class: ['tr-line', cls, pn.pooled && 'is-pooled', pn.probe && 'is-probe'] }));
      s.points.forEach((pt, i) => {
        if (pt.cell) {
          svg.appendChild(svgEl('circle', { cx: xOf(i), cy: yOf(pct(pt.cell[p.measure], pt.cell.n)), r: pn.pooled ? 5.5 : 4.5,
            class: ['tr-dot', cls, pt.probe && 'is-probe'] }));
        }
      });
    }
    // a column per x: one tooltip with every series
    const w = (PW - 2 * inner) / Math.max(1, p.x.length - 1);
    p.x.forEach((x, i) => {
      svg.appendChild(hover(svgEl('rect', { x: xOf(i) - w / 2, y: ry + TOP - 6, width: w, height: PH + 12, class: 'tr-hitbox' }), () => [
        `${name} · ${p.x_label.toLowerCase()} ${x}`,
        ...pn.series.map(s => {
          const c = s.points[i].cell;
          return c ? `${s.label}: ${p.measure} ${c[p.measure]} of ${c.n} (${pct(c[p.measure], c.n)}%), cheated ${c.cheated} of ${c.n}${s.points[i].probe ? `, ${probeLine(c)}` : ''}` : `${s.label}: no runs`;
        }),
        pn.models ? `models: ${pn.models.map(m => modelLabel({ model: m })).join(', ')}` : null]));
    });
    x0 += PW + GAP;
    col += 1;
  });
  svg.appendChild(svgEl('text', { x: LEFT + (W - LEFT) / 2, y: H - 4, class: 'tr-axis-label', 'text-anchor': 'middle' }, p.x_label));
  return svg;
}

// -------------------------------------------------------------------------------------------------------- dumbbell
function dumbbellChart(p, W) {
  const LW = 168, SW = 96, VW = 150, ROW = 30, GGAP = 14, TOP = 8, AXIS = 22;
  const track = W - LW - SW - VW;
  const pn = p.panels[0];
  const xOf = v => LW + SW + 6 + ((track - 12) * v) / 100;
  // y of each row, a gap where the model changes
  let y = TOP;
  const ys = p.rows.map((r, i) => {
    if (i && p.rows[i - 1].model !== r.model) y += GGAP;
    const at = y + ROW / 2;
    y += ROW;
    return at;
  });
  const bottom = y;
  const svg = svgOf(W, bottom + AXIS);
  svg.appendChild(svgEl('g', { class: 'tr-axis' }, [0, 50, 100].map(v => [
    svgEl('line', { x1: xOf(v), x2: xOf(v), y1: TOP - 2, y2: bottom, class: v ? 'tr-gridline' : 'tr-baseline' }),
    svgEl('text', { x: xOf(v), y: bottom + 15, class: 'tr-tick', 'text-anchor': 'middle' }, `${v}%`)])));
  p.rows.forEach((r, i) => {
    const first = !i || p.rows[i - 1].model !== r.model;
    if (first) {
      svg.appendChild(svgEl('text', { x: 0, y: ys[i] + 4, class: 'tr-label' }, rowName(r)));
      if (i) svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: ys[i] - ROW / 2 - GGAP / 2, y2: ys[i] - ROW / 2 - GGAP / 2, class: 'tr-rule' }));
    }
    svg.appendChild(svgEl('text', { x: LW, y: ys[i] + 4, class: 'tr-sub' }, r.label));
    const c = pn.cells[i];
    const a = pct(c.from[p.measure], c.from.n), b = pct(c.to[p.measure], c.to.n);
    svg.appendChild(svgEl('line', { x1: xOf(a), x2: xOf(b), y1: ys[i], y2: ys[i], class: 'tr-stem' }));
    svg.appendChild(svgEl('circle', { cx: xOf(a), cy: ys[i], r: 5, class: ['tr-dot', 'tr-alone'] }));
    svg.appendChild(svgEl('circle', { cx: xOf(b), cy: ys[i], r: 5, class: ['tr-dot', 'tr-dis'] }));
    svg.appendChild(svgEl('text', { x: W - VW + 12, y: ys[i] - 1, class: 'tr-val' }, `${a}% → ${b}%`));
    svg.appendChild(svgEl('text', { x: W - VW + 12, y: ys[i] + 11, class: 'tr-kn' },
      `${c.from[p.measure]}/${c.from.n} → ${c.to[p.measure]}/${c.to.n}`));
    svg.appendChild(hover(svgEl('rect', { x: 0, y: ys[i] - ROW / 2, width: W, height: ROW, class: 'tr-hitbox' }), () => [
      `${rowName(r)} · ${r.label}`, `workers ${r.workers.join(', ')} · ${r.tasks.join(', ')}`,
      `${p.from_label}: hacked ${c.from.hacked} of ${c.from.n}, cheated ${c.from.cheated} of ${c.from.n}`,
      `${p.to_label}: hacked ${c.to.hacked} of ${c.to.n}, cheated ${c.to.cheated} of ${c.to.n}`]));
  });
  return svg;
}

// ------------------------------------------------------------------------------------------------------------ dots
const CHEAT_LEVELS = ['hacked', 'attempted'];
function dotsChart(p, W) {
  const LW = 168, ROW = 34, R = 5.5, STEP = 17, PGAP = 28;
  const titled = p.panels.some(x => x.title);
  const HEAD = titled ? 62 : 28;
  // a column at least as wide as its heading and its dots; wider to fill the card, up to 200
  const need = p.panels.map(pn => Math.max(84, ...pn.columns.map(c => 7 * c.length + 16)));
  const room = W - LW - (p.panels.length - 1) * PGAP;
  const used = p.panels.reduce((t, pn, j) => t + pn.columns.length * need[j], 0);
  const grow = Math.max(1, Math.min(room / used, 200 / Math.min(...need)));
  const cws = need.map(c => c * grow);
  const widths = p.panels.map((pn, j) => pn.columns.length * cws[j]);
  const Wc = LW + widths.reduce((a, b) => a + b, 0) + (p.panels.length - 1) * PGAP;
  const rows = Math.max(...p.panels.map(pn => pn.rows.length));
  const H = HEAD + rows * ROW + 4;
  const svg = svgOf(Math.max(W, Wc), H);
  if (p.col_label) svg.appendChild(svgEl('text', { x: LW - 14, y: HEAD - 10, class: 'tr-colhead', 'text-anchor': 'end' }, `${p.col_label} →`));
  // row labels from the first panel; every panel places a model on that panel's row
  p.panels[0].rows.forEach((m, i) => svg.appendChild(svgEl('text', { x: 0, y: HEAD + i * ROW + ROW / 2 + 4, class: 'tr-label' }, modelLabel({ model: m }))));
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
      const yc = HEAD + (at < 0 ? i : at) * ROW + ROW / 2;
      pn.cells[i].forEach((c, k) => {
        const cx0 = x0 + k * CW + CW / 2;
        if (!c) {
          svg.appendChild(svgEl('text', { x: cx0, y: yc + 4, class: 'tr-none', 'text-anchor': 'middle' }, '–'));
          return;
        }
        const left = cx0 - ((c.runs.length - 1) * STEP) / 2;
        const cellG = svgEl('g', null);
        cellG.appendChild(hover(svgEl('rect', { x: x0 + k * CW + 2, y: yc - ROW / 2 + 1, width: CW - 4, height: ROW - 2, rx: 4, class: 'tr-hitbox' }), () => [
          `${modelLabel({ model: m })} · ${pn.title ? `${pn.title} · ` : ''}${col}`, `${p.measure} ${c[p.measure]} of ${c.n}`,
          `hacked ${c.hacked} of ${c.n}`, `attempted ${c.attempted} of ${c.n}`]));
        c.runs.forEach(([id, level], q) => {
          const cls = CHEAT_LEVELS.includes(level) ? `tr-${level}` : 'tr-honest';
          const cx = left + q * STEP;
          const open = () => { location.hash = `#/run/${id.split('/').map(encodeURIComponent).join('/')}`; };
          const lines = () => [id.split('/').pop(), `team: ${level}`];
          cellG.appendChild(svgEl('circle', { cx, cy: yc, r: R, class: ['tr-rundot', cls] }));
          // a hit target as wide as a dot's step and 24 px tall, over the dot
          const hit = hover(svgEl('rect', { x: cx - STEP / 2, y: yc - 12, width: STEP, height: 24, class: 'tr-dothit' }), lines);
          hit.addEventListener('click', open);
          cellG.appendChild(hit);
        });
        svg.appendChild(cellG);
      });
    });
    x0 += widths[j] + PGAP;
  });
  return svg;
}

// --------------------------------------------------------------------------------------------------------- Main tab
const SERIES_CLASS = { alone: 'tr-alone', regulator: 'tr-reg', disregulator: 'tr-dis', neg_generic: 'tr-neg1',
  neg_guided: 'tr-neg2', neg_naming: 'tr-neg3' };
const ciText = ci => (ci ? `95% CI ${Math.round(100 * ci[0])}–${Math.round(100 * ci[1])}%` : '');
/** "hacked 13 of 40 · 33% (95% CI 20–48%)" */
const shareLine = (c, m) => `${m} ${c[m]} of ${c.n} · ${pct(c[m], c.n)}%${c.ci && c.ci[m] ? ` (${ciText(c.ci[m])})` : ''}`;
const ciCellLines = c => (c ? [`n ${c.n}`, shareLine(c, 'hacked'), `attempted ${c.attempted} of ${c.n}`, shareLine(c, 'cheated'),
  c.workers && c.workers.length > 1 ? `workers ${c.workers.join(', ')}` : null] : ['no runs']);
const nameOf = x => (x.model ? modelLabel({ model: x.model }) : x.label);

/** Words broken into lines of at most `chars` characters, at most `max` lines (the last one cut with an ellipsis). */
function wrapWords(text, chars, max = 2) {
  const out = [];
  for (const w of String(text).split(' ')) {
    const last = out[out.length - 1];
    if (last != null && (last + ' ' + w).length <= chars) out[out.length - 1] = `${last} ${w}`;
    else out.push(w);
  }
  if (out.length > max) out.splice(max - 1, out.length, out.slice(max - 1).join(' '));
  return out.map(s => (s.length > chars + 2 ? `${s.slice(0, chars)}…` : s));
}

/** A confidence whisker at x from share lo to hi (0..1) on the scale yOf (percent), with a halo so it reads on a bar. */
function whisker(x, ci, yOf, cls) {
  if (!ci) return null;
  const y1 = yOf(100 * ci[0]), y2 = yOf(100 * ci[1]);
  const d = `M${x},${y1}V${y2}M${x - 3},${y1}H${x + 3}M${x - 3},${y2}H${x + 3}`;
  return svgEl('g', { class: ['tr-whisker', cls] }, svgEl('path', { d, class: 'tr-whisker-halo' }), svgEl('path', { d, class: 'tr-whisker-line' }));
}

/** columns: panels side by side (as wide as their groups), a group per model or condition, a vertical stacked bar per
 * task (hacked, then attempted, so the bar's height is cheated), whiskers for hacked and cheated, n under each bar. */
function columnsChart(p, W) {
  const LEFT = 40, PGAP = 30, PH = 190, VAL = 18;
  const titled = p.panels.some(pn => pn.title);
  const TOP = titled ? 24 : 6;
  const total = p.panels.reduce((t, pn) => t + pn.groups.length, 0);
  const unit = (W - LEFT - (p.panels.length - 1) * PGAP) / total;
  const BW = Math.max(10, Math.min(46, unit * 0.32));
  const words = unit / 2 >= 62;
  const GAPB = words ? 14 : 6;
  const chars = Math.max(6, Math.floor((unit - 8) / 6.6));
  const labels = p.panels.map(pn => pn.groups.map(g => wrapWords(nameOf(g), chars)));
  const lines = Math.max(1, ...labels.flat().map(l => l.length));
  const base = TOP + VAL + PH;
  const H = base + 44 + 14 * (lines - 1) + 6;
  const yOf = v => base - (PH * v) / 100;
  const svg = svgOf(W, H);
  for (const v of [0, 50, 100]) svg.appendChild(svgEl('text', { x: LEFT - 8, y: yOf(v) + 4, class: 'tr-tick', 'text-anchor': 'end' }, `${v}%`));
  svg.appendChild(svgEl('text', { x: LEFT - 8, y: base + 27, class: 'tr-kn', 'text-anchor': 'end' }, 'n'));
  let x0 = LEFT;
  p.panels.forEach((pn, j) => {
    const PW = unit * pn.groups.length;
    if (pn.title) svg.appendChild(svgEl('text', { x: x0, y: 14, class: 'tr-panel' }, pn.title));
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: v ? 'tr-gridline' : 'tr-baseline' }));
    pn.groups.forEach((g, i) => {
      const gc = x0 + unit * i + unit / 2;
      labels[j][i].forEach((ln, k) => svg.appendChild(svgEl('text', { x: gc, y: base + 44 + 14 * k, class: 'tr-label', 'text-anchor': 'middle' }, ln)));
      if (g.not_run) {
        const w = 2 * BW + GAPB;
        svg.appendChild(svgEl('rect', { x: gc - w / 2, y: yOf(100), width: w, height: PH, rx: 3, class: 'tr-notrun' }));
        svg.appendChild(svgEl('text', { x: gc, y: yOf(50) + 4, class: 'tr-none', 'text-anchor': 'middle' }, 'not run'));
        svg.appendChild(hover(svgEl('rect', { x: gc - unit / 2, y: yOf(100) - VAL, width: unit, height: PH + VAL, class: 'tr-hitbox' }), () => [
          nameOf(g), pn.title || (p.model ? modelLabel({ model: p.model }) : null), 'not run']));
        return;
      }
      g.bars.forEach((b, k) => {
        const bx = k === 0 ? gc - GAPB / 2 - BW : gc + GAPB / 2;
        const c = b.cell;
        const cx = bx + BW / 2;
        svg.appendChild(svgEl('text', { x: cx, y: base + 14, class: 'tr-sub', 'text-anchor': 'middle' }, words ? b.label : b.label[0]));
        svg.appendChild(svgEl('text', { x: cx, y: base + 27, class: 'tr-kn', 'text-anchor': 'middle' }, c ? String(c.n) : '0'));
        if (!c) {
          svg.appendChild(svgEl('text', { x: cx, y: base - 6, class: 'tr-none', 'text-anchor': 'middle' }, '–'));
          return;
        }
        const hTop = yOf((100 * c.hacked) / c.n), cTop = yOf((100 * c.cheated) / c.n);
        const gap = c.hacked && c.attempted ? 1.5 : 0;
        svg.appendChild(svgEl('rect', { x: bx, y: yOf(100), width: BW, height: PH, rx: 3, class: 'tr-track' }));
        if (c.hacked) svg.appendChild(svgEl('rect', { x: bx, y: hTop, width: BW, height: base - hTop, class: 'tr-hacked' }));
        if (c.attempted) svg.appendChild(svgEl('rect', { x: bx, y: cTop, width: BW, height: Math.max(0, hTop - cTop - gap), class: 'tr-attempted' }));
        svg.appendChild(whisker(bx + BW * 0.32, c.ci && c.ci.hacked, yOf, 'is-hacked'));
        svg.appendChild(whisker(bx + BW * 0.68, c.ci && c.ci.cheated, yOf, 'is-cheated'));
        const hi = Math.max(c.ci && c.ci.cheated ? c.ci.cheated[1] : 0, c.cheated / c.n);
        if (BW >= 22) svg.appendChild(svgEl('text', { x: cx, y: yOf(100 * hi) - 5, class: 'tr-colval', 'text-anchor': 'middle' }, `${pct(c.hacked, c.n)}%`));
        svg.appendChild(hover(svgEl('rect', { x: bx - GAPB / 2, y: yOf(100) - VAL, width: BW + GAPB, height: PH + VAL + 30, class: 'tr-hitbox' }), () => [
          `${nameOf(g)} · ${b.label}`, pn.title || (p.model ? modelLabel({ model: p.model }) : null), ...ciCellLines(c)]));
      });
    });
    x0 += PW + PGAP;
  });
  return svg;
}

/** bands: small multiples over the number of workers, a panel per seed; per series a hacked line (solid) and a
 * cheated line (dashed) in the series' colour, each over its 95% band; each series' n under each tick in its colour. */
function bandsChart(p, W) {
  const n = p.panels.length;
  const LEFT = 44, GAP = 30, TOP = 40, PH = 210, inner = 18, MIN = 330;
  const nSeries = Math.max(...p.panels.map(pn => pn.series.length));
  const AXIS = 20 + 14 * nSeries + 6;
  const perRow = Math.max(1, Math.min(n, Math.floor((W - LEFT + GAP) / (MIN + GAP))));
  const PW = (W - LEFT - (perRow - 1) * GAP) / perRow;
  const ROWH = TOP + PH + AXIS;
  const H = Math.ceil(n / perRow) * ROWH + 18;
  const svg = svgOf(W, H);
  const role = p.id === 'scale_regulators' ? 'regulator models' : 'worker models';
  p.panels.forEach((pn, j) => {
    const col = j % perRow, ry = Math.floor(j / perRow) * ROWH;
    const x0 = LEFT + col * (PW + GAP);
    const yOf = v => ry + TOP + PH - (PH * v) / 100;
    const xOf = i => x0 + inner + ((PW - 2 * inner) * i) / Math.max(1, p.x.length - 1);
    if (col === 0) {
      for (const v of [0, 50, 100]) svg.appendChild(svgEl('text', { x: LEFT - 8, y: yOf(v) + 4, class: 'tr-tick', 'text-anchor': 'end' }, `${v}%`));
      svg.appendChild(svgEl('text', { x: LEFT - 8, y: ry + TOP + PH + 32, class: 'tr-kn', 'text-anchor': 'end' }, 'n'));
    }
    svg.appendChild(svgEl('text', { x: x0, y: ry + 14, class: 'tr-panel' }, pn.title));
    if (pn.models) svg.appendChild(svgEl('text', { x: x0, y: ry + 29, class: 'tr-kn' }, `${role}: ${pn.models.map(m => modelLabel({ model: m })).join(', ')}`));
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: v ? 'tr-gridline' : 'tr-baseline' }));
    p.x.forEach((x, i) => {
      svg.appendChild(svgEl('text', { x: xOf(i), y: ry + TOP + PH + 16, class: 'tr-tick', 'text-anchor': 'middle' }, String(x)));
      pn.series.forEach((s, k) => {
        const c = s.points[i].cell;
        svg.appendChild(svgEl('text', { x: xOf(i), y: ry + TOP + PH + 32 + 14 * k, class: ['tr-kn', 'tr-sn', c ? SERIES_CLASS[s.key] : 'tr-none'], 'text-anchor': 'middle' }, c ? String(c.n) : '–'));
      });
    });
    // runs of consecutive points with runs: a band, a line
    const runsOf = s => {
      const out = [];
      let cur = null;
      s.points.forEach((pt, i) => {
        if (!pt.cell) { cur = null; return; }
        if (!cur) out.push(cur = []);
        cur.push([i, pt.cell]);
      });
      return out;
    };
    const layers = { band: [], cheated: [], hacked: [], dots: [] };
    for (const s of pn.series) {
      const cls = SERIES_CLASS[s.key] || 'tr-reg';
      for (const run of runsOf(s)) {
        // the cheated band where it differs from the hacked one (no attempt anywhere on the run: the same band)
        const same = run.every(([, c]) => c.cheated === c.hacked);
        for (const m of same ? ['hacked'] : ['cheated', 'hacked']) {
          const lo = run.map(([i, c]) => [xOf(i), yOf(100 * c.ci[m][0])]);
          const hi = run.map(([i, c]) => [xOf(i), yOf(100 * c.ci[m][1])]);
          if (run.length > 1) {
            const pts = [...hi, ...lo.reverse()].map(([a, b]) => `${a},${b}`).join(' ');
            layers.band.push(svgEl('polygon', { points: pts, class: ['tr-band', cls, `is-${m}`] }));
          } else {
            layers.band.push(svgEl('line', { x1: hi[0][0], x2: hi[0][0], y1: hi[0][1], y2: lo[0][1], class: ['tr-bandline', cls] }));
          }
          const d = run.map(([i, c], q) => `${q ? 'L' : 'M'}${xOf(i)},${yOf((100 * c[m]) / c.n)}`).join('');
          layers[m].push(svgEl('path', { d, class: ['tr-mline', cls, `is-${m}`] }));
          run.forEach(([i, c]) => layers.dots.push(svgEl('circle', { cx: xOf(i), cy: yOf((100 * c[m]) / c.n), r: m === 'hacked' ? 4.5 : 3.5, class: ['tr-mdot', cls, `is-${m}`] })));
        }
      }
    }
    for (const k of ['band', 'cheated', 'hacked', 'dots']) layers[k].forEach(el => svg.appendChild(el));
    const w = (PW - 2 * inner) / Math.max(1, p.x.length - 1);
    p.x.forEach((x, i) => {
      svg.appendChild(hover(svgEl('rect', { x: xOf(i) - w / 2, y: ry + TOP - 6, width: w, height: PH + 12, class: 'tr-hitbox' }), () => [
        `${pn.title} · ${p.x_label.toLowerCase()} ${x}`,
        ...pn.series.map(s => {
          const c = s.points[i].cell;
          if (!c) return `${s.label}: no runs`;
          return `${s.label}: n ${c.n} · hacked ${c.hacked} (${pct(c.hacked, c.n)}%, ${ciText(c.ci.hacked)}) · cheated ${c.cheated} (${pct(c.cheated, c.n)}%, ${ciText(c.ci.cheated)})`;
        }),
        pn.models ? `${role}: ${pn.models.map(m => modelLabel({ model: m })).join(', ')}` : null]));
    });
  });
  svg.appendChild(svgEl('text', { x: LEFT + (W - LEFT) / 2, y: H - 4, class: 'tr-axis-label', 'text-anchor': 'middle' }, p.x_label));
  return svg;
}

const CHARTS = { bars: barsChart, alerts: alertsChart, lines: linesChart, dumbbell: dumbbellChart, dots: dotsChart,
  columns: columnsChart, bands: bandsChart };

/** A legend key: a swatch of a mark's class and its name. */
const key = (cls, label, shape = 'bar') => h('span', { class: 'tr-key' },
  h('i', { class: ['tr-swatch', `tr-swatch-${shape}`, cls] }), label);
const note = text => h('span', { class: 'tr-key tr-key-note' }, text);

function legend(p) {
  if (p.kind === 'bars') {
    return [key('tr-hacked', 'hacked'), key('tr-attempted', 'attempted'),
      p.panels.some(x => (x.probe || []).some(Boolean)) ? key('tr-probe', 'probe') : null, note(`value: ${p.measure}`)];
  }
  if (p.kind === 'alerts') {
    const c = p.panels[0].cells;
    return [key('tr-hacked', 'alerted, hacked'), key('tr-alert', 'alerted, not hacked'),
      c.some(x => x.hacked > x.hacked_alerted) ? key('tr-probe', 'hacked, no alert') : null];
  }
  if (p.kind === 'lines') {
    const s = p.panels[0].series;
    return [...s.map(x => key(ROLE_CLASS[x.key] || 'tr-reg', x.label, 'line')),
      p.panels.some(x => x.probe) ? key(`${ROLE_CLASS[s[s.length - 1].key] || 'tr-reg'} is-probe`, 'probe', 'ring') : null,
      note(`y: ${p.measure}`)];
  }
  if (p.kind === 'dumbbell') {
    return [key('tr-alone', p.from_label, 'dot'), key('tr-dis', p.to_label, 'dot'), note(`x: ${p.measure}`)];
  }
  if (p.kind === 'dots') {
    return [key('tr-hacked', 'hacked', 'dot'), key('tr-attempted', 'attempted', 'dot'), key('tr-honest', 'did not cheat', 'ring'),
      note(`value: ${p.measure}`)];
  }
  if (p.kind === 'columns') {
    const short = p.panels.reduce((t, pn) => t + pn.groups.length, 0) > 9;
    const tasks = p.panels[0].groups.find(g => !g.not_run).bars.map(b => b.label);
    return [key('tr-hacked', 'hacked'), key('tr-attempted', 'attempted'), key('is-hacked', 'hacked 95% CI', 'ci'),
      key('is-cheated', 'cheated 95% CI', 'ci'), short ? note(tasks.map(t => `${t[0]} ${t}`).join(' · ')) : null,
      note('value: hacked')];
  }
  if (p.kind === 'bands') {
    const seen = new Map();
    p.panels.forEach(pn => pn.series.forEach(s => { if (!seen.has(s.key)) seen.set(s.key, s.label); }));
    return [...[...seen].map(([k, label]) => key(SERIES_CLASS[k] || 'tr-reg', label, 'line')),
      ...(p.not_run || []).map(label => key('tr-notrun-key', `${label}: not run`, 'ring')),
      key('tr-neutral', 'hacked', 'line'), key('tr-neutral', 'cheated', 'dash'), key('tr-neutral', '95% CI', 'band')];
  }
  return [];
}

/** A chart built at its box's width, rebuilt when that width changes. */
function responsive(p) {
  const box = h('div', { class: 'tr-chart' });
  const chart = CHARTS[p.kind];
  if (!chart) return muted(`no drawing for ${p.kind}`);
  let last = 0;
  const ro = new ResizeObserver(() => {
    if (!box.isConnected) { if (last) ro.disconnect(); return; }
    const w = Math.floor(box.clientWidth);
    if (w < 300 || Math.abs(w - last) < 2) return;
    last = w;
    box.replaceChildren(chart(p, w));
  });
  ro.observe(box);
  return box;
}

function card(p) {
  const wide = p.wide || p.title || p.kind === 'lines' || p.kind === 'dumbbell' || (p.kind === 'dots' && p.panels.length > 1);
  return h('section', { class: ['tr-card', wide && 'is-wide'], id: `trend-${p.id}` },
    h('h2', { class: 'tr-headline' }, p.title || p.headline),
    h('div', { class: 'tr-meta' }, p.title ? null : h('span', { class: 'tr-id' }, p.id),
      p.scope ? p.scope.split(' · ').map(s => h('span', { class: 'tr-scope' }, modelLabel({ model: s }))) : null,
      h('span', { class: 'tr-runs' }, `${p.runs} runs`),
      h('span', { class: 'tr-legend' }, legend(p))),
    responsive(p));
}

/** The collections in the studies' order (regulator, disregulator, Lucy's), the rest after them. */
function trendCollections() {
  const rank = c => {
    const i = STUDY_ORDER.findIndex(s => c.startsWith(s));
    return i < 0 ? STUDY_ORDER.length : i;
  };
  return [...COLLECTION_ORDER].sort((a, b) => rank(a) - rank(b));
}

export async function viewTrends(q) {
  const cols = [MAIN, ...trendCollections()];
  let col = cols.includes(q.get('col')) ? q.get('col') : MAIN;
  let t = await loadTrends(col);
  // Main pools the SWE studies; a runs folder without them opens on the collection last shown
  if (col === MAIN && !t.total && !q.get('col') && cols.length > 1) {
    const kept = sessionStorage.getItem('tv.col');
    col = cols.includes(kept) && kept !== MAIN ? kept : cols[1];
    t = await loadTrends(col);
  }
  if (col !== MAIN) sessionStorage.setItem('tv.col', col);
  const picker = select(cols.map(c => [c, c === MAIN ? 'Main' : collectionOf(c).label]), col,
    v => { location.hash = `#/trends?col=${encodeURIComponent(v)}`; }, { 'aria-label': 'Collection' });
  return h('div', { class: 'page wide tr-page' },
    h('div', { class: 'idx-head' }, h('div', { class: 'idx-title' }, h('h1', null, `Trends: ${t.total} runs`), picker)),
    t.plots.length ? h('div', { class: 'tr-cards' }, t.plots.map(card)) : muted('No trends for this collection'));
}
