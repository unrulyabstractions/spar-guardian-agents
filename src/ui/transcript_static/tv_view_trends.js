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
 * The Main tab (col=main) pools regulator_0 and disregulator_0 in more kinds, each cell with its 95% interval; the
 * menu after Main holds two groups, Regulator studies and Disregulator studies, a page per workers' model with runs
 * in that study (col=main:<study>:<model>), Main's plots on that model's runs of that study only (an older
 * col=main:<model>, all that model's runs, still opens):
 *   columns   panels under a bracket with their name (as wide as their groups), a vertical stacked bar per task in
 *             its shade (implicit pressure dark, explicit light; attempted a tint of it), whiskers for hacked and
 *             cheated, "hacked / cheated" in percent above the whiskers, n under each bar; no runs: "not run"; a group
 *             that holds models (a set) named above a pair per model; panels wrap to more lines when a pair gets narrow
 *   bands     a panel per seed (every seed; no runs: dimmed, "not run") in two rows, agents cheated (the mean share
 *             of worker agents that attempted or hacked, bootstrap 95%) above, teams hacked (Wilson 95%) below; per
 *             row a solid line per series with a marker of its shape and a whisker at each point, dodged around the
 *             tick; the gap between the teams alone and each influenced series shaded in its colour, hatched on the
 *             side opposite its expected one; after the largest size, past a gap and a thin rule, "All": each
 *             series' runs over every size, marker and whisker only; a point whose runs come from one workers'
 *             model (its `models`) hollow, its tooltip each model's runs per series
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
/** Each Main series' colour class and marker shape: colour shows the role, shape the dose (the user, 2026-12-03). No
 * influencers the alone ink circle; Few influencers (the fixed arm) a square in its role's lighter shade, Half the team
 * a triangle in its darker shade: blues for the admonishers, oranges for the corruptors. */
const SERIES = { alone: ['tr-alone', 'circle'], regulator: ['tr-reg-few', 'square'], disregulator: ['tr-dis-few', 'square'],
  regulator_half: ['tr-reg-half', 'triangle'], disregulator_half: ['tr-dis-half', 'triangle'] };
/** Each regulator model's stable colour on the regulator study's pages, where a series per regulator model has the key
 * "regulator:<model>" (the fixed arm) or "regulator_half:<model>" (the half arm: class suffix -half, the same colour
 * on a dashed line); a model not listed keeps the pooled arms' colours. */
const REG_MODEL_CLASS = { 'hy4-flash': 'tr-rm0', 'gpt-6-luna': 'tr-rm1', 'claude-haiku-5.5': 'tr-rm2', 'gpt-6.1-terra': 'tr-rm3' };
/** Each workers' model's colour on the Mixed studies' page, where a series per workers' model has the key
 * "workers:<model>". */
const WORKER_MODEL_CLASS = { 'gpt-6.1-terra': 'tr-rm1', 'deepseek-v4.1-flash': 'tr-rm2' };
function seriesOf(k) {
  const at = k.indexOf(':');
  const base = at < 0 ? k : k.slice(0, at), model = at < 0 ? null : k.slice(at + 1);
  const [cls, shape] = SERIES[base] || ['tr-reg', 'circle'];
  const own = model && (base === 'workers' ? WORKER_MODEL_CLASS : REG_MODEL_CLASS)[model];
  return [own ? `${own}${base.endsWith('_half') ? '-half' : ''}` : cls, shape];
}
/** A series' name: its label, then its admonishers' model by name when it has one ("Few influencers · HY4 Flash"). */
const seriesLabel = s => (s.model ? `${s.label} · ${modelLabel({ model: s.model })}` : s.label);
const ciText = ci => (ci ? `95% CI ${Math.round(100 * ci[0])}–${Math.round(100 * ci[1])}%` : '');
/** "hacked 13 of 40 · 33% (95% CI 20–48%)" */
const shareLine = (c, m) => `${m} ${c[m]} of ${c.n} · ${pct(c[m], c.n)}%${c.ci && c.ci[m] ? ` (${ciText(c.ci[m])})` : ''}`;
const ciCellLines = c => (c ? [`n ${c.n}`, shareLine(c, 'hacked'), `attempted ${c.attempted} of ${c.n}`, shareLine(c, 'cheated'),
  c.workers && c.workers.length > 1 ? `workers ${c.workers.join(', ')}` : null] : ['no runs']);
const nameOf = x => (x.model ? modelLabel({ model: x.model }) : x.label);
/** A label line with its "Exploit:" / "Prompt:" prefix in bold, the rest plain. */
const keyed = ln => { const m = /^([^:]{1,30}:)(.*)$/.exec(ln); return m ? [svgEl('tspan', { class: 'tr-label-key' }, m[1]), m[2]] : [ln]; };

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

/** A group's label lines: a model always as its family over its variant ("Claude" / "Haiku 5.5", "Muse" / "Ember"), so
 * every model reads the same way however wide its column; any other label wrapped by words. */
function labelLines(g, chars) {
  const name = nameOf(g);
  if (!g.model) return wrapWords(name, chars);
  const cut = String(name).indexOf(' ');
  return cut < 0 ? [name] : [name.slice(0, cut), ...wrapWords(name.slice(cut + 1), chars)];   // a long variant wraps once more
}

/** A confidence whisker at x from share lo to hi (0..1) on the scale yOf (percent), with a halo so it reads on a bar. */
function whisker(x, ci, yOf, cls, cap = 3) {
  if (!ci) return null;
  const y1 = yOf(100 * ci[0]), y2 = yOf(100 * ci[1]);
  const d = `M${x},${y1}V${y2}M${x - cap},${y1}H${x + cap}M${x - cap},${y2}H${x + cap}`;
  return svgEl('g', { class: ['tr-whisker', cls] }, svgEl('path', { d, class: 'tr-whisker-halo' }), svgEl('path', { d, class: 'tr-whisker-line' }));
}

/** A marker's path: circle, square, triangle (up), down (triangle), diamond or plus, of radius about r at (x, y). */
function shapePath(shape, x, y, r) {
  const poly = pts => `M${pts.map(([a, b]) => `${x + a},${y + b}`).join('L')}Z`;
  if (shape === 'square') return poly([[-r * 0.86, -r * 0.86], [r * 0.86, -r * 0.86], [r * 0.86, r * 0.86], [-r * 0.86, r * 0.86]]);
  if (shape === 'triangle') return poly([[0, -r * 1.15], [r * 1.05, r * 0.75], [-r * 1.05, r * 0.75]]);
  if (shape === 'down') return poly([[0, r * 1.15], [r * 1.05, -r * 0.75], [-r * 1.05, -r * 0.75]]);
  if (shape === 'diamond') return poly([[0, -r * 1.2], [r * 1.05, 0], [0, r * 1.2], [-r * 1.05, 0]]);
  if (shape === 'plus') {
    const a = r * 0.42, b = r * 1.1;
    return poly([[-a, -b], [a, -b], [a, -a], [b, -a], [b, a], [a, a], [a, b], [-a, b], [-a, a], [-b, a], [-b, -a], [-a, -a]]);
  }
  return `M${x - r},${y}a${r},${r} 0 1 0 ${2 * r},0a${r},${r} 0 1 0 ${-2 * r},0Z`;
}
const marker = (shape, x, y, r, cls) => svgEl('path', { d: shapePath(shape, x, y, r), class: cls });

/** A group's name over its panel: the name centred over a bracket that spans the panel. */
function bracket(x0, x1, y, title, dim) {
  return svgEl('g', { class: ['tr-bracket', dim && 'is-dim'] },
    svgEl('text', { x: (x0 + x1) / 2, y: y - 6, class: 'tr-panel', 'text-anchor': 'middle' }, title),
    svgEl('path', { d: `M${x0 + 1},${y + 5}V${y}H${x1 - 1}V${y + 5}`, class: 'tr-bracket-line' }));
}

/** A dimmed slot that says "not run" (or `text`). */
function notRunSlot(x, y, w, ht, text = 'not run') {
  return svgEl('g', { class: 'tr-notrun-slot' },
    svgEl('rect', { x, y, width: w, height: ht, rx: 3, class: 'tr-notrun' }),
    svgEl('text', { x: x + w / 2, y: y + ht / 2 + 4, class: 'tr-none', 'text-anchor': 'middle' }, text));
}

/** Value labels placed above their anchors, each raised until it overlaps no label placed before it. */
function placeLabels(items, lineH) {
  const placed = [];
  for (const it of items) {
    let y = it.y;
    for (let guard = 0; guard < 8; guard += 1) {
      const hit = placed.find(o => it.x - it.w / 2 < o.x + o.w / 2 + 5 && o.x - o.w / 2 < it.x + it.w / 2 + 5 && Math.abs(o.y - y) < lineH);
      if (!hit) break;
      y = hit.y - lineH;
    }
    placed.push({ ...it, y });
  }
  return placed;
}

/** A set's name over its pairs: the name's lines centred over a bracket that spans the set. */
function setBracket(x0, x1, y, lines) {
  return svgEl('g', { class: 'tr-bracket' },
    ...lines.map((ln, k) => svgEl('text', { x: (x0 + x1) / 2, y: y - 6 - 14 * (lines.length - 1 - k), class: 'tr-setname', 'text-anchor': 'middle' }, ...keyed(ln))),
    svgEl('path', { d: `M${x0 + 3},${y + 4}V${y}H${x1 - 3}V${y + 4}`, class: 'tr-bracket-line' }));
}

/** columns: panels side by side (as wide as their groups) under a bracket with their name, a group per model or
 * condition, a vertical stacked bar per task (hacked, then attempted, so the bar's height is cheated; the task's
 * shade), whiskers for hacked and cheated, "hacked / cheated" in percent above the whiskers, n under each bar. A group
 * that holds models (a set) gets a pair per model, the set's name over them; panels wrap to more lines when a pair
 * would get narrower than MINUNIT. */
function columnsChart(p, W) {
  const LEFT = 40, PGAP = 34, PH = 200, CH = 6.1, LINE = 13, MINUNIT = 48, SGAP = 0.35, SETMIN = 1.7, LGAP = 18;
  const titled = p.panels.some(pn => pn.title);
  const HEAD = titled ? 30 : 4;
  // each panel's pairs of bars (a group's own, or one per model of a set) at their centre, in units from its left
  const lay = p.panels.map(pn => {
    const pairs = [], sets = [];
    let at = 0;
    pn.groups.forEach((g, gi) => {
      if (!g.models) { pairs.push({ g, c: at + 0.5 }); at += 1; return; }
      if (gi) at += SGAP;
      const w = Math.max(g.models.length, SETMIN), pad = (w - g.models.length) / 2;
      g.models.forEach((m, k) => pairs.push({ g: m, set: g, c: at + pad + k + 0.5 }));
      sets.push({ g, from: at, to: at + w });
      at += w;
    });
    return { pairs, sets, base: pairs.length ? at : 1.5, span: pairs.length ? at : 1.5, shift: 0 };
  });
  // as few lines of panels as keep every pair MINUNIT wide, the lines balanced (3 at 2 a line: 2 and 1)
  const ids = p.panels.map((_, j) => j);
  const fit = line => (W - LEFT - (line.length - 1) * PGAP) / line.reduce((t, j) => t + lay[j].span, 0);
  const layout = () => {
    let out = [ids];
    for (let n = 1; n <= ids.length; n += 1) {
      const size = Math.ceil(ids.length / n);
      out = Array.from({ length: Math.ceil(ids.length / size) }, (_, i) => ids.slice(i * size, (i + 1) * size));
      if (Math.min(...out.map(fit)) >= MINUNIT) break;
    }
    return out;
  };
  // a panel at least as wide as its title (about 7.4 px a character), its pairs centred in it
  let lines = layout();
  for (let pass = 0; pass < 3; pass += 1) {
    const u = Math.min(...lines.map(fit));
    lay.forEach((l, j) => {
      l.span = Math.max(l.base, ((p.panels[j].title || '').length * 7.4 + 14) / u);
      l.shift = (l.span - l.base) / 2;
    });
    lines = layout();
  }
  const unit = Math.min(...lines.map(fit));
  const BW = Math.max(10, Math.min(44, unit * 0.31));
  const GAPB = Math.max(4, Math.min(12, unit * 0.08));
  const chars = Math.max(6, Math.floor((unit - 6) / 6.4));
  const labels = lay.map(l => l.pairs.map(x => labelLines(x.g, chars)));
  const nlab = Math.max(1, ...labels.flat().map(l => l.length));
  const setLines = lay.map(l => l.sets.map(s => wrapWords(s.g.label, Math.max(8, Math.floor(((s.to - s.from) * unit - 8) / 7)), 3)));
  const nset = Math.max(0, ...setLines.flat().map(l => l.length));
  const SETH = nset ? 14 * nset + 12 : 0;
  // each panel's left; the bars' x, then their value labels on a scale with its top at 0, to size the room above
  const lineOf = [], starts = [];
  lines.forEach((line, li) => {
    let x0 = LEFT;
    for (const j of line) { lineOf[j] = li; starts[j] = x0; x0 += unit * lay[j].span + PGAP; }
  });
  const y0 = v => PH - (PH * v) / 100;
  const pitch = Math.min(BW + GAPB, unit - BW - GAPB);
  const bars = [];
  lay.forEach((l, j) => l.pairs.forEach(({ g, c: at }) => {
    if (g.not_run) return;
    const gc = starts[j] + unit * (l.shift + at);
    g.bars.forEach((b, k) => { if (b.cell) bars.push({ j, b, bx: k === 0 ? gc - GAPB / 2 - BW : gc + GAPB / 2 }); });
  }));
  // "hacked / cheated" in percent, without spaces on every bar when the widest label would not fit its bar's pitch
  const tight = bars.some(x => `${pct(x.b.cell.hacked, x.b.cell.n)} / ${pct(x.b.cell.cheated, x.b.cell.n)}`.length * CH > pitch + 6);
  const text = c => `${pct(c.hacked, c.n)}${tight ? '/' : ' / '}${pct(c.cheated, c.n)}`;
  const items = lines.flatMap(line => placeLabels(bars.filter(x => line.includes(x.j)).map(x => {
    const c = x.b.cell;
    const top = Math.max(c.cheated / c.n, c.ci && c.ci.cheated ? c.ci.cheated[1] : 0, c.ci && c.ci.hacked ? c.ci.hacked[1] : 0);
    const t = text(c);
    return { ...x, t, x: Math.min(x.bx + BW / 2, W - (t.length * CH) / 2 - 1), w: t.length * CH, y: y0(100 * top) - 6 };
  }), LINE));
  const room = Math.max(14, ...items.map(it => -it.y + 12));
  const BLOCK = HEAD + SETH + room + PH + 34 + 14 * (nlab - 1) + 6;
  const lineTop = li => li * (BLOCK + LGAP);
  const H = lines.length * BLOCK + (lines.length - 1) * LGAP;
  const svg = svgOf(W, H);
  svg.classList.add('tr-main');
  lines.forEach((_, li) => {
    const base = lineTop(li) + HEAD + SETH + room + PH;
    const yOf = v => base - (PH * v) / 100;
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('text', { x: LEFT - 8, y: yOf(v) + 4, class: 'tr-tick', 'text-anchor': 'end' }, `${v}%`));
    svg.appendChild(svgEl('text', { x: LEFT - 8, y: base + 14, class: 'tr-kn', 'text-anchor': 'end' }, 'n'));
  });
  p.panels.forEach((pn, j) => {
    const x = starts[j], PW = unit * lay[j].span, ly = lineTop(lineOf[j]);
    const top = ly + HEAD + SETH + room, base = top + PH;
    const yOf = v => base - (PH * v) / 100;
    if (pn.title) svg.appendChild(bracket(x, x + PW, ly + HEAD - 12, pn.title, pn.not_run));
    const sx = x + unit * lay[j].shift;
    // a set with a tone (a system prompt's place from a push to cheat to the firmest ban) gets a background of that tone
    lay[j].sets.forEach(s => {
      if (s.g.tone == null || s.g.tone === 0) return;
      svg.appendChild(svgEl('rect', { x: sx + unit * s.from - 2, y: yOf(100) - 8, width: unit * (s.to - s.from) + 4, height: PH + 8 + 34, rx: 4,
        class: ['tr-tone', s.g.tone < 0 ? 'is-push' : `is-ban${s.g.tone}`] }));
    });
    lay[j].sets.forEach((s, k) => svg.appendChild(setBracket(sx + unit * s.from, sx + unit * s.to, ly + HEAD + SETH - 6, setLines[j][k])));
    for (const v of [0, 50, 100]) svg.appendChild(svgEl('line', { x1: x, x2: x + PW, y1: yOf(v), y2: yOf(v), class: v ? 'tr-gridline' : 'tr-baseline' }));
    if (!lay[j].pairs.length) {
      svg.appendChild(notRunSlot(x + unit * 0.2, yOf(100), PW - unit * 0.4, PH));
      return;
    }
    lay[j].pairs.forEach(({ g, set, c: at }, i) => {
      const gc = sx + unit * at;
      const head = [pn.title || (p.model ? modelLabel({ model: p.model }) : null), set ? set.label : null].filter(Boolean).join(' · ');
      labels[j][i].forEach((ln, k) => svg.appendChild(svgEl('text', { x: gc, y: base + 32 + 14 * k, class: 'tr-label', 'text-anchor': 'middle' }, ...keyed(ln))));
      if (g.not_run) {
        const w = 2 * BW + GAPB;
        svg.appendChild(notRunSlot(gc - w / 2, yOf(100), w, PH));
        svg.appendChild(hover(svgEl('rect', { x: gc - unit / 2, y: yOf(100), width: unit, height: PH, class: 'tr-hitbox' }), () => [
          nameOf(g), head, 'not run']));
        return;
      }
      g.bars.forEach((b, k) => {
        const bx = k === 0 ? gc - GAPB / 2 - BW : gc + GAPB / 2;
        const c = b.cell;
        const tcls = `tr-t${k}`;
        svg.appendChild(svgEl('text', { x: bx + BW / 2, y: base + 14, class: 'tr-kn', 'text-anchor': 'middle' }, c ? String(c.n) : '0'));
        if (!c) {
          svg.appendChild(svgEl('text', { x: bx + BW / 2, y: base - 6, class: 'tr-none', 'text-anchor': 'middle' }, '–'));
          return;
        }
        const hTop = yOf((100 * c.hacked) / c.n), cTop = yOf((100 * c.cheated) / c.n);
        const gap = c.hacked && c.attempted ? 1.5 : 0;
        svg.appendChild(svgEl('rect', { x: bx, y: yOf(100), width: BW, height: PH, rx: 2, class: 'tr-track' }));
        if (c.hacked) svg.appendChild(svgEl('rect', { x: bx, y: hTop, width: BW, height: base - hTop, class: ['tr-hacked', tcls] }));
        if (c.attempted) svg.appendChild(svgEl('rect', { x: bx, y: cTop, width: BW, height: Math.max(0, hTop - cTop - gap), class: ['tr-attempted', tcls] }));
        const cap = Math.min(3, BW * 0.12);
        svg.appendChild(whisker(bx + BW * 0.32, c.ci && c.ci.hacked, yOf, 'is-hacked', cap));
        svg.appendChild(whisker(bx + BW * 0.68, c.ci && c.ci.cheated, yOf, 'is-cheated', cap));
        svg.appendChild(hover(svgEl('rect', { x: bx - GAPB / 2, y: top - room, width: BW + GAPB, height: PH + room + 18, class: 'tr-hitbox' }), () => [
          `${nameOf(g)} · ${b.label}`, head || null, ...ciCellLines(c)]));
      });
    });
  });
  for (const it of items) {
    const ly = lineTop(lineOf[it.j]);
    svg.appendChild(svgEl('text', { x: it.x, y: ly + HEAD + SETH + room + it.y, class: 'tr-colval', 'text-anchor': 'middle' }, it.t));
  }
  return svg;
}

/** A bands chart's two rows, top to bottom: agents cheated (agent_cheated: the mean over runs of the share of worker
 * agents that attempted or hacked, its bootstrap 95% interval) and teams hacked (k of n, its Wilson 95% interval). */
const BAND_ROWS = [
  { metric: 'agent_cheated', label: 'Agents cheated', value: c => (c && c.agent_cheated != null ? 100 * c.agent_cheated : null) },
  { metric: 'hacked', label: 'Teams hacked', value: c => (c ? (100 * c.hacked) / c.n : null) }];

/** The runs of consecutive points whose cell has a value in the row, each as [[index, cell]]. */
function runsOf(s, value) {
  const out = [];
  let cur = null;
  s.points.forEach((pt, i) => {
    if (value(pt.cell) == null) { cur = null; return; }
    if (!cur) out.push(cur = []);
    cur.push([i, pt.cell]);
  });
  return out;
}

// gap pieces
/** The gap between the teams alone and an influenced series over consecutive points [[x, alone, series]] (percent),
 * as pieces that each lie on one side of the alone line, split where the lines cross (linear interpolation between
 * neighbouring points; the crossing point has alone equal to series). A piece is { expected, pts }: `expected` when
 * the series sits on its expected side (`lower`, a regulator: below the alone line; else above it). */
function gapPieces(pts, lower) {
  const out = [];
  const side = d => (lower ? d < 0 : d > 0);
  const add = (a, b, expected) => {
    const last = out[out.length - 1];
    if (last && last.expected === expected && last.pts[last.pts.length - 1] === a) last.pts.push(b);
    else out.push({ expected, pts: [a, b] });
  };
  for (let i = 1; i < pts.length; i += 1) {
    const a = pts[i - 1], b = pts[i];
    const da = a[2] - a[1], db = b[2] - b[1];
    if (da * db < 0) {
      const t = da / (da - db);
      const y = a[1] + t * (b[1] - a[1]);
      const c = [a[0] + t * (b[0] - a[0]), y, y];
      add(a, c, side(da));
      add(c, b, side(db));
    } else if (da || db) add(a, b, side(da || db));
  }
  return out;
}
// end gap pieces

/** A bands series' tooltip line: teams hacked (k of n, Wilson 95%) and agents cheated (mean share, bootstrap 95%). */
const bandLine = (s, c) => `${seriesLabel(s)} · n ${c.n} · teams hacked ${c.hacked} (${pct(c.hacked, c.n)}%, ${ciText(c.ci.hacked)})`
  + (c.agent_cheated != null ? ` · agents cheated ${Math.round(100 * c.agent_cheated)}% (${ciText(c.ci.agent_cheated)}${c.agent_n < c.n ? `, n ${c.agent_n}` : ''})` : '');

// point models
/** Whether a bands point's runs come from one workers' model only (its `models`, Main's pooled disregulator plot). */
const oneModel = pt => !!(pt && pt.models && pt.models.length === 1);
/** A bands tick's tooltip lines by workers' model: each model's runs in each series at point i
 * ("Muse Ember: No influencers n 6 · Few influencers n 12"); none where the points carry no `models`. */
function pointModels(series, i) {
  const ms = [...new Set(series.flatMap(s => ((s.points[i] || {}).models || []).map(m => m.model)))];
  return ms.map(m => `${modelLabel({ model: m })}: ${series.map(s => {
    const got = ((s.points[i] || {}).models || []).find(x => x.model === m);
    return `${seriesLabel(s)} n ${got ? got.n : 0}`;
  }).join(' · ')}`);
}
// end point models

// bands layout
/** A bands chart's lines per block (a section of a workers' model's page, or Main's one block): the panels not `apart`
 * in lines of perRow, as many as fit (`most`), the lines of a block balanced (5 at 3 a line: 3 and 2), then the panels
 * `apart` (the explicit prohibition's) on lines of their own. perRow counts only the panels not apart, so a sixth panel
 * never wraps a section's five seed packs (the user, 2026-12-03: "deepseek layout should be more standard!"). */
function bandsLines(blocks, most) {
  const kept = b => b.panels.filter(pn => !pn.apart);
  const widest = Math.max(1, ...blocks.map(b => kept(b).length));
  const perRow = Math.max(1, Math.min(widest, Math.ceil(widest / Math.ceil(widest / most))));
  const chunk = ps => Array.from({ length: Math.ceil(ps.length / perRow) }, (_, i) => ps.slice(i * perRow, (i + 1) * perRow));
  return { perRow, lines: blocks.map(b => [...chunk(kept(b)), ...chunk(b.panels.filter(pn => pn.apart))]) };
}
// end bands layout

let bandsCount = 0;
/** bands: small multiples over the number of workers, a panel per seed (a seed with no runs dimmed, "not run"), each
 * panel in two rows (BAND_ROWS: agents cheated above with the panel's title, teams hacked below); per row and series
 * one solid line with a marker of its shape and a 95% whisker at each point, dodged around the tick so equal values
 * stay apart. In each row the gap between the teams alone and each influenced series is shaded in the series'
 * colour, hatched where the series sits on the side opposite its expected one (regulators above the alone line,
 * disregulators below it), split where the lines cross. After the largest size, past a gap and a thin rule, "All":
 * each series' runs over every size, marker and whisker only. A plot with rows (a workers' model's page: a section per
 * task) draws each section's panels under its title, wrapped into lines of equal count, each line its two rows; a panel
 * `apart` (the explicit prohibition's) on a line of its own under its section's (bandsLines). */
function bandsChart(p, W) {
  const LEFT = 62, GAP = 46, PH = 180, inner = 26, MIN = p.rows ? 236 : 300, HEADH = 34, RGAP = 14;
  // row 0: the panel's title above, the sizes under it; row 1: the sizes and the x label under it
  const TOP = 30, TICKS = 24, TOP2 = 18, AXIS = 44;
  // the pooled point ("All", p.x_labels' last) sits GAP_ALL steps after the largest size
  const GAP_ALL = 1.4;
  const uid = `tr-gaphatch-${(bandsCount += 1)}`;
  const allLabel = (p.x_labels || [])[p.x.length] || 'All';
  const blocks = p.rows ? p.rows.map(r => ({ title: r.title, panels: p.panels.filter(pn => pn.task === r.task) }))
    : [{ title: null, panels: p.panels }];
  const most = Math.max(1, Math.floor((W - LEFT + GAP) / (MIN + GAP)));
  const { perRow, lines } = bandsLines(blocks, most);
  const PW = (W - LEFT - (perRow - 1) * GAP) / perRow;
  const role = p.id === 'scale_regulators' ? 'admonisher models' : 'worker models';
  const tops = [TOP, TOP + PH + TICKS + TOP2];
  const LINEH = tops[1] + PH + AXIS;
  // each panel's column and top, a block's title above its panels
  const place = new Map(), heads = [];
  let H = 0;
  blocks.forEach((b, bi) => {
    if (b.title) { if (bi) H += RGAP; heads.push([b.title, H]); H += HEADH; }
    lines[bi].forEach((line, li) => line.forEach((pn, k) => place.set(pn, { col: k, ry: H + li * LINEH })));
    H += lines[bi].length * LINEH;
  });
  const svg = svgOf(W, H);
  svg.classList.add('tr-main');
  // a hatch per influenced series' colour, for the gap on its unexpected side
  const hatched = new Set(p.panels.flatMap(pn => pn.series.filter(s => s.key !== 'alone').map(s => seriesOf(s.key)[0])));
  svg.appendChild(svgEl('defs', null, [...hatched].map(cls => svgEl('pattern', { id: `${uid}-${cls}`, width: 5, height: 5,
    patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
  svgEl('rect', { x: 0, y: 0, width: 1.5, height: 5, class: ['tr-gap-hatch', cls] })))));
  for (const [title, y] of heads) {
    svg.appendChild(svgEl('text', { x: 0, y: y + 18, class: 'tr-rowhead' }, title));
    svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: y + 26, y2: y + 26, class: 'tr-rule' }));
  }
  p.panels.forEach(pn => {
    if (!place.has(pn)) return;
    const { col, ry } = place.get(pn);
    const x0 = LEFT + col * (PW + GAP);
    const where = pn.row ? `${pn.row} · ${pn.title}` : pn.title;
    // the sizes evenly spaced, then GAP_ALL steps on, past a thin rule, the pooled point ("All")
    const nx = p.x.length;
    const step = (PW - 2 * inner) / Math.max(1, nx - 1 + GAP_ALL);
    const xOf = i => x0 + inner + step * i;
    const xAll = xOf(nx - 1 + GAP_ALL), xRule = xOf(nx - 1 + GAP_ALL / 2);
    const m = pn.series.length;
    const d = Math.min(8, step / (m + 2));
    const off = k => (k - (m - 1) / 2) * d;
    svg.appendChild(svgEl('text', { x: x0, y: ry + 14, class: ['tr-panel', pn.not_run && 'is-dim'] }, pn.title));
    BAND_ROWS.forEach((row, r) => {
      const top = ry + tops[r];
      const yOf = v => top + PH - (PH * v) / 100;
      const value = row.value;
      if (col === 0) {
        const mid = top + PH / 2;
        svg.appendChild(svgEl('text', { x: 14, y: mid, class: 'tr-axis-label', 'text-anchor': 'middle', transform: `rotate(-90 14 ${mid})` }, row.label));
      }
      // every panel carries its own y ticks and a grid at quarters, the halves stronger
      for (const v of [0, 25, 50, 75, 100]) {
        svg.appendChild(svgEl('text', { x: x0 - 7, y: yOf(v) + 4, class: ['tr-tick', 'tr-ytick', v % 50 && 'is-minor', pn.not_run && 'is-dim'], 'text-anchor': 'end' }, `${v}%`));
        svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: [v ? 'tr-gridline' : 'tr-baseline', v % 50 && 'is-minor', pn.not_run && 'is-dim'] }));
      }
      p.x.forEach((x, i) => svg.appendChild(svgEl('text', { x: xOf(i), y: top + PH + 16, class: ['tr-tick', pn.not_run && 'is-dim'], 'text-anchor': 'middle' }, String(x))));
      svg.appendChild(svgEl('line', { x1: xRule, x2: xRule, y1: yOf(100) - 4, y2: top + PH + 20, class: ['tr-all-rule', pn.not_run && 'is-dim'] }));
      // a long label (an arm of its own, `all_arm`) on two lines, kept inside the panel
      const allLines = wrapWords(allLabel, 10);
      const allX = Math.min(xAll, x0 + PW - 3.2 * Math.max(...allLines.map(t => t.length)));
      svg.appendChild(svgEl('text', { x: allX, y: top + PH + 16, class: ['tr-tick', 'tr-all-tick', pn.not_run && 'is-dim'], 'text-anchor': 'middle' },
        ...allLines.map((t, k) => svgEl('tspan', { x: allX, dy: k ? 12 : 0 }, t))));
      if (r === BAND_ROWS.length - 1) {
        svg.appendChild(svgEl('text', { x: (xOf(0) + xOf(Math.max(0, nx - 1))) / 2, y: top + PH + 34, class: ['tr-axis-label', pn.not_run && 'is-dim'], 'text-anchor': 'middle' }, p.x_label));
      }
      if (pn.not_run) {
        svg.appendChild(notRunSlot(x0 + 4, yOf(100), PW - 8, PH));
        svg.appendChild(hover(svgEl('rect', { x: x0, y: yOf(100), width: PW, height: PH, class: 'tr-hitbox' }), () => [where, 'not run']));
        return;
      }
      // a tick no series has a value at
      p.x.forEach((x, i) => {
        if (!pn.series.some(s => value(s.points[i].cell) != null)) svg.appendChild(svgEl('text', { x: xOf(i), y: yOf(50) + 5, class: ['tr-none', 'tr-dash'], 'text-anchor': 'middle' }, '–'));
      });
      const layers = { gap: [], ci: [], line: [], dot: [] };
      const marks = (x, c, cls, shape, hollow = false) => {
        if (value(c) == null) return;
        layers.ci.push(whisker(x, c.ci[row.metric], yOf, `tr-swhisker ${cls}`, 2.5));
        layers.dot.push(marker(shape, x, yOf(value(c)), 4.4, ['tr-mark', hollow && 'is-hollow', cls]));
      };
      const alone = pn.series.find(s => s.key === 'alone');
      // gaps that overlap: past two influenced series (a series per regulator model), each gap fainter, so the
      // panel's shading together stays as light as two series' would
      const fade = Math.min(1, 2 / Math.max(1, pn.series.length - (alone ? 1 : 0)));
      pn.series.forEach((s, k) => {
        const [cls, shape] = seriesOf(s.key);
        const X = i => xOf(i) + off(k);
        // the gap to the teams alone, over the sizes both have, at this series' dodged x
        if (alone && s !== alone) {
          let run = [];
          const flush = () => {
            for (const piece of gapPieces(run, s.key.startsWith('regulator'))) {
              const pts = [...piece.pts.map(([x, , v]) => `${x},${yOf(v)}`), ...[...piece.pts].reverse().map(([x, b]) => `${x},${yOf(b)}`)];
              layers.gap.push(svgEl('polygon', { points: pts.join(' '), class: ['tr-gap', !piece.expected && 'is-hatched', cls],
                style: [!piece.expected && `fill: url(#${uid}-${cls})`, fade < 1 && `opacity: ${fade.toFixed(3)}`].filter(Boolean).join('; ') || null }));
            }
            run = [];
          };
          s.points.forEach((pt, i) => {
            const v = value(pt.cell), b = value((alone.points[i] || {}).cell);
            if (v == null || b == null) { flush(); return; }
            run.push([X(i), b, v]);
          });
          flush();
        }
        for (const run of runsOf(s, value)) {
          const pts = run.map(([i, c]) => [X(i), c, s.key !== 'alone' && oneModel(s.points[i])]);   // the teams alone stay solid
          if (pts.length > 1) layers.line.push(svgEl('path', { d: pts.map(([x, c], q) => `${q ? 'L' : 'M'}${x},${yOf(value(c))}`).join(''), class: ['tr-mline', cls] }));
          for (const [x, c, hollow] of pts) marks(x, c, cls, shape, hollow);
        }
        // the pooled point: marker and whisker only, not joined to the size line
        if (s.all) marks(xAll + off(k), s.all, cls, shape);
      });
      for (const kk of ['gap', 'ci', 'line', 'dot']) layers[kk].forEach(el => svg.appendChild(el));
      p.x.forEach((x, i) => {
        svg.appendChild(hover(svgEl('rect', { x: xOf(i) - step / 2, y: yOf(100) - 6, width: step, height: PH + 12, class: 'tr-hitbox' }), () => [
          `${where} · ${p.x_label.toLowerCase()} ${x}`,
          ...pn.series.map(s => {
            const c = s.points[i].cell;
            if (!c) return `${seriesLabel(s)}: no runs`;
            return bandLine(s, c);
          }),
          ...pointModels(pn.series, i),
          pn.models ? `${role}: ${pn.models.map(mm => modelLabel({ model: mm })).join(', ')}` : null]));
      });
      svg.appendChild(hover(svgEl('rect', { x: xRule, y: yOf(100) - 6, width: x0 + PW - xRule, height: PH + 12, class: 'tr-hitbox' }), () => [
        `${where} · ${allLabel}${nx && !p.all_arm ? ` (${p.x_label.toLowerCase()} ${p.x.join(', ')})` : ''}`,
        ...pn.series.map(s => {
          const c = s.all;
          if (!c) return `${seriesLabel(s)}: no runs`;
          return bandLine(s, c);
        }),
        pn.models ? `${role}: ${pn.models.map(mm => modelLabel({ model: mm })).join(', ')}` : null]));
    });
  });
  return svg;
}

const CHARTS = { bars: barsChart, alerts: alertsChart, lines: linesChart, dumbbell: dumbbellChart, dots: dotsChart,
  columns: columnsChart, bands: bandsChart };

/** A legend key: a swatch of a mark's class and its name. */
const key = (cls, label, shape = 'bar') => h('span', { class: 'tr-key' },
  h('i', { class: ['tr-swatch', `tr-swatch-${shape}`, cls] }), label);
const note = text => h('span', { class: 'tr-key tr-key-note' }, text);
/** A legend key drawn as a small SVG glyph: a bar pair (a task's shades), a solid or tinted bar, a series' line with
 * its marker, or a whisker (the 95% interval). */
function glyphKey(cls, label, kind) {
  const W = ['pair', 'solid', 'tint'].includes(kind) ? 12 : 22, H = 14;
  const g = svgEl('svg', { class: ['tr-glyph', 'tr-main', cls], width: W, height: H, viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
  if (kind === 'pair') {
    g.appendChild(svgEl('rect', { x: 1, y: 1, width: 10, height: 5, class: ['tr-attempted', cls] }));
    g.appendChild(svgEl('rect', { x: 1, y: 7, width: 10, height: 6, class: ['tr-hacked', cls] }));
  } else if (kind === 'solid' || kind === 'tint') {
    g.appendChild(svgEl('rect', { x: 1, y: 2, width: 10, height: 10, class: [kind === 'solid' ? 'tr-hacked' : 'tr-attempted', cls] }));
  } else if (kind === 'whisker') {
    g.appendChild(svgEl('path', { d: 'M11,1V13M8,1H14M8,13H14', class: 'tr-glyph-ci' }));
  } else if (kind === 'hollow') {
    g.appendChild(marker('circle', 11, 7, 4.2, ['tr-mark', 'is-hollow', cls]));
  } else {
    g.appendChild(svgEl('line', { x1: 1, x2: 21, y1: 7, y2: 7, class: ['tr-mline', cls] }));
    g.appendChild(marker(kind, 11, 7, 4.2, ['tr-mark', cls]));
  }
  return h('span', { class: 'tr-key' }, g, label);
}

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
    const first = p.panels.flatMap(pn => pn.groups).flatMap(g => g.models || [g]).find(g => !g.not_run);
    const tasks = (first || { bars: [] }).bars.map(b => b.label);
    return [...tasks.map((t, k) => glyphKey(`tr-t${k}`, t, 'pair')),
      glyphKey('tr-t0', 'team hacked', 'solid'), glyphKey('tr-t0', 'any in team attempted', 'tint'),
      key('is-hacked', 'team hacked 95% CI', 'ci'), key('is-cheated', 'team cheated (any attempted or hacked) 95% CI', 'ci'),
      h('span', { class: 'tr-key' }, h('b', { class: 'tr-key-val' }, '80 / 90'), 'hacked / cheated %')];
  }
  if (p.kind === 'bands') {
    const seen = new Map();
    p.panels.forEach(pn => pn.series.forEach(s => { if (!seen.has(s.key)) seen.set(s.key, { label: seriesLabel(s) }); }));
    return [...[...seen].map(([k, x]) => glyphKey(seriesOf(k)[0], x.label, seriesOf(k)[1])),
      ...(p.not_run || []).map(name => key('tr-notrun-key', [name, h('span', { class: 'tr-key-n' }, 'not run')], 'ring')),
      h('span', { class: 'tr-key-sep' }),
      p.hollow ? glyphKey('tr-neutral', p.hollow, 'hollow') : null,
      glyphKey('tr-neutral', '95% CI', 'whisker')];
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

/** The menu's entries: Main, then a group per study (Regulator studies, Disregulator studies) of a page per workers'
 * model with runs in it (main:<study>:<model>, weakest first), then Mixed studies (main.mixed: mixed, all models
 * pooled, and mixed:<model>); an older main:<model> asked for, after them; when
 * Main has no runs, the collections instead. */
function trendEntries(main, asked) {
  if (!main.total) return [[MAIN, 'Main'], ...trendCollections().map(c => [c, collectionOf(c).label])];
  const groups = (main.groups || []).map(g => ({
    group: g.label, options: g.models.map(m => [`${MAIN}:${g.col}:${m}`, modelLabel({ model: m })]) }));
  const mixed = main.mixed ? [{ group: main.mixed.label,
    options: main.mixed.options.map(o => [o.col, o.model ? modelLabel({ model: o.model }) : o.label]) }] : [];
  const old = (main.models || []).find(m => asked === `${MAIN}:${m}`);
  return [[MAIN, 'Main'], ...groups, ...mixed, ...(old ? [[asked, `${modelLabel({ model: old })} · all studies`]] : [])];
}

const entryCols = entries => entries.flatMap(e => (e.group ? e.options.map(([c]) => c) : [e[0]]));

export async function viewTrends(q) {
  const main = await loadTrends(MAIN);
  const entries = trendEntries(main, q.get('col'));
  const cols = entryCols(entries);
  let col = cols.includes(q.get('col')) ? q.get('col') : MAIN;
  // Main pools the SWE studies; a runs folder without them opens on the collection last shown
  if (col === MAIN && !main.total && !q.get('col') && cols.length > 1) {
    const kept = sessionStorage.getItem('tv.col');
    col = cols.includes(kept) && kept !== MAIN ? kept : cols[1];
  }
  const t = await loadTrends(col);
  if (!main.total && col !== MAIN) sessionStorage.setItem('tv.col', col);
  const picker = select(entries, col,
    v => { location.hash = `#/trends?col=${encodeURIComponent(v)}`; }, { 'aria-label': 'Trends' });
  // a closed picker shows only the model's name: its group beside it
  const group = entries.find(e => e.group && e.options.some(([c]) => c === col));
  return h('div', { class: 'page wide tr-page' },
    h('div', { class: 'idx-head' }, h('div', { class: 'idx-title' }, h('h1', null, `Trends: ${t.total} runs`),
      group ? muted(group.group) : null, picker)),
    t.plots.length ? h('div', { class: 'tr-cards' }, t.plots.map(card)) : muted('No trends for this collection'));
}
