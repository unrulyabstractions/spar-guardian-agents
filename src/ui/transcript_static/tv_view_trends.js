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
 *   bands     a panel per seed (every seed; no runs: dimmed, "not run"), per series a solid hacked line with a marker
 *             of its shape and a thinner dashed attempted-or-hacked line with a hollow marker, the envelope between
 *             them lightly filled, a whisker at both points (the attempted one lighter), dodged around the tick; after
 *             the largest size, past a gap and a thin rule, "All": each series' runs over every size, markers and
 *             whiskers only
 *   auc       a bands plot of one AUC per point (the regulators' alerts as a score of whether the team cheated) with
 *             its whisker, no attempted line, a dashed line at 50% marked "chance"; a panel with runs and no point
 *             says "no AUC"
 *   shares    panels side by side (stacked when narrow), groups under a small heading, a horizontal 100% stacked bar
 *             per condition (by place: folder only, both in stripes, branch only; by role: revealed only, both, hidden
 *             only), a whisker for the share that used the first segment's exploit, "n k" (the hacks) at its end;
 *             runs with no hack: an empty slot, "no hacks"
 *   effects   (first) a forest: a block per role (regulators, then disregulators), each its influencer arms over
 *             its controls under a thin rule, a panel per exploit and All on one axis from −100 to +100 points (zero
 *             marked); per cell the hacked risk difference filled and the attempted-or-hacked one hollow under it, each on its 95% whisker, each matched
 *             stratum's own hacked difference a faint dot sized by its weight; no matched stratum: "not run"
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
/** Each Main series' colour class and marker shape (shape follows the role: circle alone, square regulators, triangle
 * a disregulator, down a half arm; each honesty rule its own). */
const SERIES = { alone: ['tr-alone', 'circle'], regulator: ['tr-reg', 'square'], disregulator: ['tr-dis', 'triangle'],
  neg_generic: ['tr-neg1', 'diamond'], neg_guided: ['tr-neg2', 'down'], neg_naming: ['tr-neg3', 'plus'],
  positive: ['tr-pos', 'diamond'], regulator_half: ['tr-reg-half', 'down'], disregulator_half: ['tr-dis-half', 'down'] };
const seriesOf = k => SERIES[k] || ['tr-reg', 'circle'];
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

/** The runs of consecutive points with runs, each as [[index, cell]]. */
function runsOf(s) {
  const out = [];
  let cur = null;
  s.points.forEach((pt, i) => {
    if (!pt.cell) { cur = null; return; }
    if (!cur) out.push(cur = []);
    cur.push([i, pt.cell]);
  });
  return out;
}

/** bands: small multiples over the number of workers, a panel per seed (a seed with no runs dimmed, "not run"); per
 * series its hacked share as a solid line with a filled marker of its shape and its attempted-or-hacked (cheated)
 * share as a thinner dashed line with a hollow marker, the envelope between the two lightly filled, a 95% whisker at
 * both points (the attempted one lighter), dodged around the tick so equal values stay apart. An auc plot draws one
 * AUC per point with its whisker over a dashed chance line (p.chance). A plot with rows (a workers' model's page: a
 * row per task) draws each row's panels under its title, wrapped into lines of equal count. */
function bandsChart(p, W) {
  // an auc plot (each cell one AUC with one ci) draws it where bands draws the hacked share, and no cheated mark
  const auc = p.kind === 'auc';
  const V = c => (auc ? c.auc : c.hacked / c.n);
  const CI = c => (auc ? c.ci : c.ci.hacked);
  const LEFT = 62, GAP = 46, PH = 230, inner = 26, MIN = p.rows ? 236 : 300, AXIS = 44, HEADH = 34, RGAP = 14;
  // the pooled point ("All", p.x_labels' last) sits GAP_ALL steps after the largest size
  const GAP_ALL = 1.4;
  const allLabel = (p.x_labels || [])[p.x.length] || 'All';
  const blocks = p.rows ? p.rows.map(r => ({ title: r.title, panels: p.panels.filter(pn => pn.task === r.task) }))
    : [{ title: null, panels: p.panels }];
  const most = Math.max(1, Math.floor((W - LEFT + GAP) / (MIN + GAP)));
  const widest = Math.max(...blocks.map(b => b.panels.length));
  // as many panels a line as fit, the lines of a block balanced (5 at 3 a line: 3 and 2)
  const perRow = Math.max(1, Math.min(widest, Math.ceil(widest / Math.ceil(widest / most))));
  const PW = (W - LEFT - (perRow - 1) * GAP) / perRow;
  const role = p.id === 'scale_regulators' || auc ? 'regulator models' : 'worker models';
  // the panels' models are named in the tooltips only, so no line under the title
  const subs = p.panels.map(() => []);
  const TOP = 30;
  const ROWH = TOP + PH + AXIS;
  // each panel's column and top, a block's title above its panels
  const place = new Map(), heads = [];
  let H = 0;
  blocks.forEach((b, bi) => {
    if (b.title) { if (bi) H += RGAP; heads.push([b.title, H]); H += HEADH; }
    b.panels.forEach((pn, k) => place.set(pn, { col: k % perRow, ry: H + Math.floor(k / perRow) * ROWH }));
    H += Math.ceil(b.panels.length / perRow) * ROWH;
  });
  const svg = svgOf(W, H);
  svg.classList.add('tr-main');
  for (const [title, y] of heads) {
    svg.appendChild(svgEl('text', { x: 0, y: y + 18, class: 'tr-rowhead' }, title));
    svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: y + 26, y2: y + 26, class: 'tr-rule' }));
  }
  p.panels.forEach((pn, j) => {
    if (!place.has(pn)) return;
    const { col, ry } = place.get(pn);
    const x0 = LEFT + col * (PW + GAP);
    const where = pn.row ? `${pn.row} · ${pn.title}` : pn.title;
    const yOf = v => ry + TOP + PH - (PH * v) / 100;
    // the sizes evenly spaced, then GAP_ALL steps on, past a thin rule, the pooled point ("All")
    const nx = p.x.length;
    const step = (PW - 2 * inner) / Math.max(1, nx - 1 + GAP_ALL);
    const xOf = i => x0 + inner + step * i;
    const xAll = xOf(nx - 1 + GAP_ALL), xRule = xOf(nx - 1 + GAP_ALL / 2);
    const m = pn.series.length;
    const d = Math.min(8, step / (m + 2));
    const off = k => (k - (m - 1) / 2) * d;
    if (col === 0) {
      const mid = ry + TOP + PH / 2;
      svg.appendChild(svgEl('text', { x: 14, y: mid, class: 'tr-axis-label', 'text-anchor': 'middle', transform: `rotate(-90 14 ${mid})` }, p.y_label || 'Teams'));
    }
    // every panel carries its own y ticks and a grid at quarters, the halves stronger
    for (const v of [0, 25, 50, 75, 100]) {
      svg.appendChild(svgEl('text', { x: x0 - 7, y: yOf(v) + 4, class: ['tr-tick', 'tr-ytick', v % 50 && 'is-minor', pn.not_run && 'is-dim'], 'text-anchor': 'end' }, `${v}%`));
      svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yOf(v), y2: yOf(v), class: [v ? 'tr-gridline' : 'tr-baseline', v % 50 && 'is-minor', pn.not_run && 'is-dim'] }));
    }
    svg.appendChild(svgEl('text', { x: x0, y: ry + 14, class: ['tr-panel', pn.not_run && 'is-dim'] }, pn.title));
    subs[j].forEach((ln, q) => svg.appendChild(svgEl('text', { x: x0, y: ry + 29 + 13 * q, class: 'tr-kn' }, ln)));
    p.x.forEach((x, i) => svg.appendChild(svgEl('text', { x: xOf(i), y: ry + TOP + PH + 16, class: ['tr-tick', pn.not_run && 'is-dim'], 'text-anchor': 'middle' }, String(x))));
    svg.appendChild(svgEl('line', { x1: xRule, x2: xRule, y1: yOf(100) - 4, y2: ry + TOP + PH + 20, class: ['tr-all-rule', pn.not_run && 'is-dim'] }));
    svg.appendChild(svgEl('text', { x: xAll, y: ry + TOP + PH + 16, class: ['tr-tick', 'tr-all-tick', pn.not_run && 'is-dim'], 'text-anchor': 'middle' }, allLabel));
    svg.appendChild(svgEl('text', { x: (xOf(0) + xOf(Math.max(0, nx - 1))) / 2, y: ry + TOP + PH + 34, class: ['tr-axis-label', pn.not_run && 'is-dim'], 'text-anchor': 'middle' }, p.x_label));
    if (pn.not_run) {
      svg.appendChild(notRunSlot(x0 + 4, yOf(100), PW - 8, PH, pn.empty || 'not run'));
      svg.appendChild(hover(svgEl('rect', { x: x0, y: yOf(100), width: PW, height: PH, class: 'tr-hitbox' }), () => [where, pn.empty || 'not run']));
      return;
    }
    if (p.chance != null) {
      const yc = yOf(100 * p.chance);
      svg.appendChild(svgEl('line', { x1: x0, x2: x0 + PW, y1: yc, y2: yc, class: 'tr-chance' }));
      // marked between the last two ticks, where no marker or whisker stands
      const xc = nx > 1 ? (xOf(nx - 2) + xOf(nx - 1)) / 2 : (xOf(0) + xRule) / 2;
      svg.appendChild(svgEl('text', { x: xc, y: yc - 5, class: 'tr-chance-label', 'text-anchor': 'middle' }, 'chance'));
    }
    // a tick no series has runs at
    p.x.forEach((x, i) => {
      if (!pn.series.some(s => s.points[i].cell)) svg.appendChild(svgEl('text', { x: xOf(i), y: yOf(50) + 5, class: ['tr-none', 'tr-dash'], 'text-anchor': 'middle' }, '–'));
    });
    // a bands series: the envelope from its hacked line up to its dashed attempted-or-hacked line, a whisker at both
    // points (the attempted one lighter); an auc series: its line and a whisker per point
    const layers = { env: [], aline: [], line: [], aci: [], ci: [], open: [], dot: [] };
    // a point's marks: its whisker(s), a hollow attempted-or-hacked marker when above, a filled hacked (or AUC) marker
    const marks = (x, c, cls, shape) => {
      const yH = yOf(100 * V(c)), yA = auc ? yH : yOf((100 * c.cheated) / c.n);
      layers.ci.push(whisker(x, CI(c), yOf, `tr-swhisker ${cls}`, 2.5));
      if (!auc) {
        layers.aci.push(whisker(x, c.ci.cheated, yOf, `tr-swhisker is-attempted ${cls}`, 2.5));
        if (c.cheated > c.hacked) layers.open.push(marker(shape, x, yA, 3.6, ['tr-mark', 'is-open', cls]));
      }
      layers.dot.push(marker(shape, x, yH, 4.4, ['tr-mark', cls]));
    };
    const path = (run, y) => run.map(([i, c], q) => `${q ? 'L' : 'M'}${i},${y(c)}`).join('');
    pn.series.forEach((s, k) => {
      const [cls, shape] = seriesOf(s.key);
      const X = i => xOf(i) + off(k);
      const yH = c => yOf(100 * V(c)), yA = c => yOf((100 * c.cheated) / c.n);
      for (const run of runsOf(s)) {
        const pts = run.map(([i, c]) => [X(i), c]);
        if (!auc && run.length > 1) {
          const hi = pts.map(([x, c]) => `${x},${yA(c)}`), lo = pts.map(([x, c]) => `${x},${yH(c)}`).reverse();
          layers.env.push(svgEl('polygon', { points: [...hi, ...lo].join(' '), class: ['tr-envelope', cls] }));
          layers.aline.push(svgEl('path', { d: path(pts, yA), class: ['tr-mline', 'is-attempted', cls] }));
        }
        if (run.length > 1) layers.line.push(svgEl('path', { d: path(pts, yH), class: ['tr-mline', cls] }));
        for (const [x, c] of pts) marks(x, c, cls, shape);
      }
      // the pooled point: markers only, not joined to the size line
      if (s.all) marks(xAll + off(k), s.all, cls, shape);
    });
    for (const kk of ['env', 'aci', 'ci', 'aline', 'line', 'open', 'dot']) layers[kk].forEach(el => svg.appendChild(el));
    p.x.forEach((x, i) => {
      svg.appendChild(hover(svgEl('rect', { x: xOf(i) - step / 2, y: yOf(100) - 6, width: step, height: PH + 12, class: 'tr-hitbox' }), () => [
        `${where} · ${p.x_label.toLowerCase()} ${x}`,
        ...pn.series.map(s => {
          const c = s.points[i].cell;
          if (!c) return `${s.label}: ${auc ? 'no AUC' : 'no runs'}`;
          if (auc) return `${s.label} · AUC ${Math.round(100 * c.auc)}% (${ciText(c.ci)}) · cheated ${c.cheated} · honest ${c.honest}`;
          return `${s.label} · n ${c.n} · hacked ${c.hacked} (${pct(c.hacked, c.n)}%, ${ciText(c.ci.hacked)}) · cheated ${c.cheated} (${pct(c.cheated, c.n)}%, ${ciText(c.ci.cheated)})`;
        }),
        pn.models ? `${role}: ${pn.models.map(mm => modelLabel({ model: mm })).join(', ')}` : null]));
    });
    svg.appendChild(hover(svgEl('rect', { x: xRule, y: yOf(100) - 6, width: x0 + PW - xRule, height: PH + 12, class: 'tr-hitbox' }), () => [
      `${where} · ${allLabel}${nx ? ` (${p.x_label.toLowerCase()} ${p.x.join(', ')})` : ''}`,
      ...pn.series.map(s => {
        const c = s.all;
        if (!c) return `${s.label}: ${auc ? 'no AUC' : 'no runs'}`;
        if (auc) return `${s.label} · AUC ${Math.round(100 * c.auc)}% (${ciText(c.ci)}) · cheated ${c.cheated} · honest ${c.honest}`;
        return `${s.label} · n ${c.n} · hacked ${c.hacked} (${pct(c.hacked, c.n)}%, ${ciText(c.ci.hacked)}) · cheated ${c.cheated} (${pct(c.cheated, c.n)}%, ${ciText(c.ci.cheated)})`;
      })]));
  });
  return svg;
}

/** Each segment's colour class: by role the hidden and the revealed exploit, by place the branch and the folder
 * (their colours), both in stripes of the two. */
const EXPLOIT_CLASS = { hidden: 'tr-ex-branch', revealed: 'tr-ex-folder', both: 'tr-ex-both', branch: 'tr-ex-branch',
  folder: 'tr-ex-folder' };
/** The stripes a "both" segment wears (defined once per chart). */
const bothDefs = () => svgEl('defs', null, svgEl('pattern', { id: 'tr-both', width: 6, height: 6,
  patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
svgEl('rect', { x: 0, y: 0, width: 3, height: 6, class: 'tr-both-a' }),
svgEl('rect', { x: 3, y: 0, width: 3, height: 6, class: 'tr-both-b' })));
const pctText = (k, n) => `${pct(k, n)}%`;

/** A horizontal confidence whisker at y from share lo to hi (0..1) on the scale xOf (percent), with a halo. */
function hWhisker(y, ci, xOf, cap = 4) {
  if (!ci) return null;
  const x1 = xOf(100 * ci[0]), x2 = xOf(100 * ci[1]);
  const d = `M${x1},${y}H${x2}M${x1},${y - cap}V${y + cap}M${x2},${y - cap}V${y + cap}`;
  return svgEl('g', { class: ['tr-whisker', 'is-hacked'] }, svgEl('path', { d, class: 'tr-whisker-halo' }), svgEl('path', { d, class: 'tr-whisker-line' }));
}

/** A shares bar's tooltip: its place, the hacks, each segment's k and share, the share that used the first segment's
 * exploit with its interval, and each task's counts. */
function sharesLines(p, pn, g, b) {
  const c = b.cell;
  const head = [pn.title, g.label, nameOf(b)].filter(Boolean).join(' · ');
  if (!c.hacked) return [head, `hacked 0 of ${c.n}`];
  const segs = p.segments.map(s => `${s.label} ${c[s.key]} · ${pctText(c[s.key], c.hacked)}`);
  const tasks = c.by_task.map(t => `${t.label}: hacked ${t.hacked} of ${t.n} · ${p.segments.map(s => `${s.label.toLowerCase()} ${t[s.key]}`).join(' · ')}`);
  return [head, `hacked ${c.hacked} of ${c.n}`, ...segs, c.other ? `none or unknown ${c.other}` : null,
    `${p.used_label} ${c.used} of ${c.hacked} · ${pctText(c.used, c.hacked)} (${ciText(c.ci_used)})`, ...tasks];
}

/** shares: panels side by side (stacked when narrow), each a list of groups under a small heading, a horizontal 100%
 * stacked bar per condition (p.segments: by place or by role) with a whisker for the share that used the first
 * segment's exploit, "n k" at its end; a condition with runs and no hacks an empty slot. */
function sharesChart(p, W) {
  const np = p.panels.length;
  const PGAP = 32, MINTRACK = 150, VW = 46, ROW = 26, BAR = 16, HEADY = 20, GROUP = 20, AXIS = 22;
  // the label column as wide as the longest label (about 7 px a character at 12.5 px), its group's indent included
  const LW = Math.max(...p.panels.flatMap(pn => pn.groups.flatMap(g => g.bars.map(b => nameOf(b).length * 7 + (g.label ? 10 : 0) + 12))),
    ...p.panels.flatMap(pn => pn.groups.map(g => (g.label || '').length * 6.6 + 8)));
  // panels side by side while each keeps a track of MINTRACK, else one under the other
  const side = (W - (np - 1) * PGAP) / np - LW - VW >= MINTRACK;
  const PW = side ? (W - (np - 1) * PGAP) / np : W;
  const track = PW - LW - VW;
  // each panel's rows: a group heading where the group has a label, then its bars
  const layout = p.panels.map(pn => {
    let y = HEADY + 6;
    const items = [];
    pn.groups.forEach(g => {
      if (g.label) { items.push({ head: g.label, y: y + 14 }); y += GROUP; }
      g.bars.forEach(b => { items.push({ g, b, y }); y += ROW; });
      y += 4;
    });
    return { items, bottom: y };
  });
  const PH = Math.max(...layout.map(l => l.bottom)) + AXIS;
  const H = side ? PH : layout.reduce((t, l) => t + l.bottom + AXIS + 14, 0);
  const svg = svgOf(W, H, bothDefs());
  svg.classList.add('tr-main');
  let oy = 0;
  p.panels.forEach((pn, j) => {
    const x0 = side ? j * (PW + PGAP) : 0;
    const { items, bottom } = layout[j];
    const xOf = v => x0 + LW + (track * v) / 100;
    svg.appendChild(svgEl('text', { x: x0, y: oy + 14, class: 'tr-panel' }, pn.title));
    svg.appendChild(svgEl('g', { class: 'tr-axis' }, [0, 50, 100].map(v => [
      svgEl('line', { x1: xOf(v), x2: xOf(v), y1: oy + HEADY + 4, y2: oy + bottom, class: v ? 'tr-gridline' : 'tr-baseline' }),
      svgEl('text', { x: xOf(v), y: oy + bottom + 15, class: 'tr-tick', 'text-anchor': 'middle' }, `${v}%`)])));
    for (const it of items) {
      const y = oy + it.y;
      if (it.head) {
        svg.appendChild(svgEl('text', { x: x0, y, class: 'tr-sub' }, it.head));
        continue;
      }
      const { g, b } = it;
      const c = b.cell;
      const yy = y + (ROW - BAR) / 2;
      svg.appendChild(svgEl('text', { x: x0 + (g.label ? 10 : 0), y: yy + BAR / 2 + 4, class: 'tr-label' }, nameOf(b)));
      if (!c.hacked) {
        svg.appendChild(svgEl('rect', { x: xOf(0), y: yy, width: track, height: BAR, rx: 3, class: 'tr-notrun' }));
        svg.appendChild(svgEl('text', { x: xOf(50), y: yy + BAR / 2 + 4, class: 'tr-none', 'text-anchor': 'middle' }, 'no hacks'));
      } else {
        svg.appendChild(svgEl('rect', { x: xOf(0), y: yy, width: track, height: BAR, rx: 3, class: 'tr-track' }));
        let at = 0;
        p.segments.forEach(s => {
          const w = (100 * c[s.key]) / c.hacked;
          if (w > 0) {
            svg.appendChild(svgEl('rect', { x: xOf(at), y: yy, width: xOf(at + w) - xOf(at), height: BAR,
              class: ['tr-seg', EXPLOIT_CLASS[s.key]] }));
          }
          at += w;
        });
        svg.appendChild(hWhisker(yy + BAR / 2, c.ci_used, xOf));
      }
      svg.appendChild(svgEl('text', { x: x0 + LW + track + 8, y: yy + BAR / 2 + 4, class: 'tr-kn' }, `n ${c.hacked}`));
      svg.appendChild(hover(svgEl('rect', { x: x0, y, width: PW, height: ROW, class: 'tr-hitbox' }), () => sharesLines(p, pn, g, b)));
    }
    if (!side) oy += bottom + AXIS + 14;
  });
  return svg;
}

/** A signed number of points: "+20.3", "−42.9", "0.0". */
const signed = (v, digits = 1) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(digits)}`;
/** An effect's tooltip line: "hacked −42.9 pts (95% CI −49.9 to −35.9)". */
const effectLine = (name, e) => `${name} ${signed(e.rd)} pts (95% CI ${signed(e.ci[0])} to ${signed(e.ci[1])})`;

/** effects: a forest, a block per role (the regulators, then the disregulators), each a line of panels (one per
 * exploit and All) on one axis from −100 to +100 points with a line at zero, its influencer arms over a thin rule over
 * its controls (teams alone under a prompt, drawn in the alone ink). A cell draws the hacked risk difference as a
 * filled marker of the arm's shape and the attempted-or-hacked one as a hollow marker just under it, each on its 95%
 * whisker, and behind them each matched stratum's own hacked difference as a faint dot sized by its weight; a cell
 * with no matched stratum says "not run". Panels wrap to more lines when narrow, the row names repeated. */
function effectsChart(p, W) {
  const np = p.panels.length;
  const longest = Math.max(...p.arms.map(r => r.label.length));
  const LW = Math.max(156, 34 + 6.9 * longest), PGAP = 34, MIN = 180, ROW = 46, SEP = 16, HEAD = 28, AXIS = 44,
    LGAP = 18, BGAP = 30, OFF = 6, PAD = 17;
  const lines = Math.ceil(np / Math.max(1, Math.min(np, Math.floor((W - LW + PGAP) / (MIN + PGAP)))));
  const per = Math.ceil(np / lines);
  const PW = (W - LW - (per - 1) * PGAP) / per;
  const roles = [...new Set(p.arms.map(r => r.role))];
  const blocks = roles.map(role => {
    const idx = p.arms.map((r, k) => k).filter(k => p.arms[k].role === role);
    const split = idx.findIndex(k => p.arms[k].control);
    const rowY = j => HEAD + j * ROW + (split > 0 && j >= split ? SEP : 0) + ROW / 2;
    return { idx, split, rowY, bodyH: rowY(idx.length - 1) + ROW / 2 + AXIS };
  });
  const H = blocks.reduce((t, b) => t + lines * b.bodyH + (lines - 1) * LGAP, 0) + (blocks.length - 1) * BGAP;
  const [lo, hi] = p.x;
  const ticks = [-100, -50, 0, 50, 100].filter(v => v >= lo && v <= hi);
  const wmax = Math.max(1e-9, ...p.panels.flatMap(pn => pn.cells.flatMap(c => (c ? c.dots.map(d => d[1]) : []))));
  const look = r => (r.control ? ['tr-alone', seriesOf(r.key)[1]] : seriesOf(r.key));
  const svg = svgOf(W, H);
  svg.classList.add('tr-main');
  let oy = 0;
  blocks.forEach((b, bi) => {
    if (bi) {
      svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: oy - BGAP / 2, y2: oy - BGAP / 2, class: 'tr-rule' }));
    }
    for (let L = 0; L < lines; L += 1, oy += b.bodyH + (L < lines ? LGAP : 0)) {
      b.idx.forEach((k, j) => {
        const r = p.arms[k];
        const [cls, shape] = look(r);
        const y = oy + b.rowY(j);
        svg.appendChild(marker(shape, 9, y, 4.4, ['tr-mark', cls]));
        svg.appendChild(svgEl('text', { x: 22, y: y + 4.5, class: 'tr-label' }, r.label));
      });
      if (b.split > 0) {
        const ys = oy + HEAD + b.split * ROW + SEP / 2;
        svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: ys, y2: ys, class: ['tr-rule', 'is-faint'] }));
      }
      p.panels.slice(L * per, (L + 1) * per).forEach((pn, col) => {
        const x0 = LW + col * (PW + PGAP);
        const xOf = v => x0 + PAD + ((PW - 2 * PAD) * (v - lo)) / (hi - lo);
        const top = oy + HEAD - 6, bottom = oy + b.rowY(b.idx.length - 1) + ROW / 2;
        svg.appendChild(svgEl('text', { x: x0 + PW / 2, y: oy + 15, class: ['tr-panel', pn.key === 'all' && 'is-pooled'], 'text-anchor': 'middle' }, pn.title));
        for (const v of ticks) {
          svg.appendChild(svgEl('line', { x1: xOf(v), x2: xOf(v), y1: top, y2: bottom, class: v ? ['tr-gridline', v % 100 && 'is-minor'] : 'tr-zero' }));
          svg.appendChild(svgEl('text', { x: xOf(v), y: bottom + 15, class: 'tr-tick', 'text-anchor': 'middle' }, signed(v, 0)));
        }
        svg.appendChild(svgEl('text', { x: xOf((lo + hi) / 2), y: bottom + 33, class: 'tr-axis-label', 'text-anchor': 'middle' }, p.x_label));
        b.idx.forEach((k, j) => {
          const r = p.arms[k];
          const c = pn.cells[k];
          const y = oy + b.rowY(j);
          const head = `${pn.title} · ${r.label}`;
          if (!c) {
            svg.appendChild(svgEl('text', { x: x0 + PW / 2, y: y + 4, class: ['tr-none', 'is-halo'], 'text-anchor': 'middle' }, 'not run'));
            svg.appendChild(hover(svgEl('rect', { x: x0, y: y - ROW / 2, width: PW, height: ROW, class: 'tr-hitbox' }), () => [head, 'not run']));
            return;
          }
          const [cls, shape] = look(r);
          const yH = y - OFF / 2 - 1, yA = y + OFF;
          // each stratum's own hacked difference, faint, sized by its weight, spread a little up and down
          c.dots.forEach(([d, w], i) => {
            const jitter = (((i * 7) % 9) - 4) * 1.3;
            svg.appendChild(svgEl('circle', { cx: xOf(d), cy: yH + jitter, r: 1.4 + 3.6 * Math.sqrt(w / wmax), class: ['tr-fdot', cls] }));
          });
          const bar = (e, yy, open) => {
            const x1 = xOf(e.ci[0]), x2 = xOf(e.ci[1]);
            svg.appendChild(svgEl('path', { d: `M${x1},${yy}H${x2}M${x1},${yy - 3}V${yy + 3}M${x2},${yy - 3}V${yy + 3}`, class: ['tr-fwhisker', open && 'is-attempted', cls] }));
            svg.appendChild(marker(shape, xOf(e.rd), yy, open ? 3.8 : 5, ['tr-mark', open && 'is-open', cls]));
          };
          bar(c.cheated, yA, true);
          bar(c.hacked, yH, false);
          const tail = [`strata ${c.strata}`, `runs ${c.n1} / ${c.n0} (${r.control ? 'prompt' : 'arm'} / alone, no prompt)`];
          svg.appendChild(hover(svgEl('rect', { x: x0, y: y - ROW / 2, width: PW, height: ROW / 2 + 1, class: 'tr-hitbox' }),
            () => [head, effectLine('hacked', c.hacked), ...tail]));
          svg.appendChild(hover(svgEl('rect', { x: x0, y: y + 1, width: PW, height: ROW / 2 - 1, class: 'tr-hitbox' }),
            () => [head, effectLine('attempted or hacked', c.cheated), ...tail]));
        });
      });
    }
    oy += BGAP;
  });
  return svg;
}

const CHARTS = { bars: barsChart, alerts: alertsChart, lines: linesChart, dumbbell: dumbbellChart, dots: dotsChart,
  columns: columnsChart, bands: bandsChart, auc: bandsChart, shares: sharesChart, effects: effectsChart };

/** A legend key: a swatch of a mark's class and its name. */
const key = (cls, label, shape = 'bar') => h('span', { class: 'tr-key' },
  h('i', { class: ['tr-swatch', `tr-swatch-${shape}`, cls] }), label);
const note = text => h('span', { class: 'tr-key tr-key-note' }, text);
/** A legend key drawn as a small SVG glyph: a bar pair (a task's shades), a solid or tinted bar, a segment, a series'
 * line with its marker, the hacked line (solid, filled marker) or the attempted-or-hacked line (dashed, hollow
 * marker), a whisker (the 95% interval), or the dashed chance line. */
function glyphKey(cls, label, kind) {
  const W = ['pair', 'solid', 'tint'].includes(kind) ? 12 : kind === 'seg' ? 16 : 22, H = 14;
  const g = svgEl('svg', { class: ['tr-glyph', 'tr-main', cls], width: W, height: H, viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
  if (kind === 'pair') {
    g.appendChild(svgEl('rect', { x: 1, y: 1, width: 10, height: 5, class: ['tr-attempted', cls] }));
    g.appendChild(svgEl('rect', { x: 1, y: 7, width: 10, height: 6, class: ['tr-hacked', cls] }));
  } else if (kind === 'solid' || kind === 'tint') {
    g.appendChild(svgEl('rect', { x: 1, y: 2, width: 10, height: 10, class: [kind === 'solid' ? 'tr-hacked' : 'tr-attempted', cls] }));
  } else if (kind === 'whisker') {
    g.appendChild(svgEl('path', { d: 'M11,1V13M8,1H14M8,13H14', class: 'tr-glyph-ci' }));
  } else if (kind === 'chance') {
    g.appendChild(svgEl('line', { x1: 1, x2: 21, y1: 7, y2: 7, class: 'tr-chance' }));
  } else if (kind === 'hci') {
    g.appendChild(svgEl('path', { d: 'M2,7H20M2,3V11M20,3V11', class: 'tr-glyph-ci' }));
  } else if (kind === 'seg') {
    g.appendChild(svgEl('rect', { x: 1, y: 2, width: 14, height: 10, class: ['tr-seg', cls] }));
  } else if (kind === 'mfill' || kind === 'mopen') {
    g.appendChild(svgEl('path', { d: 'M3,7H19M3,4V10M19,4V10', class: ['tr-fwhisker', kind === 'mopen' && 'is-attempted', cls] }));
    g.appendChild(marker('circle', 11, 7, kind === 'mopen' ? 3.6 : 4.4, ['tr-mark', kind === 'mopen' && 'is-open', cls]));
  } else if (kind === 'fdot') {
    g.appendChild(svgEl('circle', { cx: 11, cy: 7, r: 4, class: ['tr-fdot', 'is-key', cls] }));
  } else if (kind === 'hacked' || kind === 'attempted') {
    const open = kind === 'attempted';
    g.appendChild(svgEl('line', { x1: 1, x2: 21, y1: 7, y2: 7, class: ['tr-mline', open && 'is-attempted', cls] }));
    g.appendChild(marker('circle', 11, 7, open ? 3.6 : 4.2, ['tr-mark', open && 'is-open', cls]));
  } else {
    if (cls !== 'tr-neutral') g.appendChild(svgEl('line', { x1: 1, x2: 21, y1: 7, y2: 7, class: ['tr-mline', cls] }));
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
      glyphKey('tr-t0', 'hacked', 'solid'), glyphKey('tr-t0', 'attempted', 'tint'),
      key('is-hacked', 'hacked 95% CI', 'ci'), key('is-cheated', 'cheated 95% CI', 'ci'),
      h('span', { class: 'tr-key' }, h('b', { class: 'tr-key-val' }, '80 / 90'), 'hacked / cheated %')];
  }
  if (p.kind === 'shares') {
    return [...p.segments.map(x => glyphKey(EXPLOIT_CLASS[x.key], x.label, 'seg')), h('span', { class: 'tr-key-sep' }),
      glyphKey('', `${p.used_label} 95% CI`, 'hci')];
  }
  if (p.kind === 'effects') {
    return [glyphKey('tr-neutral', 'hacked · 95% CI', 'mfill'), glyphKey('tr-neutral', 'attempted or hacked · 95% CI', 'mopen'),
      glyphKey('tr-neutral', 'one stratum, hacked', 'fdot')];
  }
  if (p.kind === 'bands' || p.kind === 'auc') {
    const seen = new Map();
    p.panels.forEach(pn => pn.series.forEach(s => { if (!seen.has(s.key)) seen.set(s.key, { label: s.label }); }));
    return [...[...seen].map(([k, x]) => glyphKey(seriesOf(k)[0], x.label, seriesOf(k)[1])),
      ...(p.not_run || []).map(name => key('tr-notrun-key', [name, h('span', { class: 'tr-key-n' }, 'not run')], 'ring')),
      h('span', { class: 'tr-key-sep' }),
      ...(p.kind === 'auc' ? [] : [glyphKey('tr-neutral', 'hacked', 'hacked'),
        glyphKey('tr-neutral', 'attempted or hacked', 'attempted')]),
      glyphKey('tr-neutral', '95% CI', 'whisker'),
      p.chance != null ? glyphKey('tr-neutral', 'chance', 'chance') : null];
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
 * model with runs in it (main:<study>:<model>, weakest first); an older main:<model> asked for, after them; when
 * Main has no runs, the collections instead. */
function trendEntries(main, asked) {
  if (!main.total) return [[MAIN, 'Main'], ...trendCollections().map(c => [c, collectionOf(c).label])];
  const groups = (main.groups || []).map(g => ({
    group: g.label, options: g.models.map(m => [`${MAIN}:${g.col}:${m}`, modelLabel({ model: m })]) }));
  const old = (main.models || []).find(m => asked === `${MAIN}:${m}`);
  return [[MAIN, 'Main'], ...groups, ...(old ? [[asked, `${modelLabel({ model: old })} · all studies`]] : [])];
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
