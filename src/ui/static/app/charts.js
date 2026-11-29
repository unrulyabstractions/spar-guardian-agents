/* Chart helpers the transcript viewer's page imports.
 * They hold the SVG builder, the role glyphs, the shared tooltip and the axis ticks.
 *
 *   import { svgEl, withTip } from './charts.js';
 *   const box = svgEl('svg', { width: 200, height: 40 });
 */
import { appendAll, h } from './dom.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
export const r2 = n => Math.round(n * 100) / 100;

/** Build an SVG element. Strings in children become text nodes; attrs never take markup. */
export function svgEl(tag, attrs, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.setAttribute('class', Array.isArray(v) ? v.filter(Boolean).join(' ') : v);
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, typeof v === 'number' ? String(r2(v)) : String(v));
    }
  }
  appendAll(el, children);
  return el;
}

// Roles: shape carries the role (circle worker, square regulator, triangle disregulator);
// the Okabe-Ito colours fill the glyph through the --role-* tokens in style.css.
export const ROLE_ORDER = ['disregulator', 'worker', 'regulator'];
/** A role glyph centred on (cx, cy). cls replaces the role fill class (outcome fills in the cascade). */
export function roleGlyph(role, cx, cy, r, cls) {
  const c = ['glyph', cls || 'role-' + (ROLE_ORDER.includes(role) ? role : 'none')];
  if (role === 'regulator') {
    const a = r * 0.88;
    return svgEl('rect', { class: c, x: cx - a, y: cy - a, width: 2 * a, height: 2 * a });
  }
  if (role === 'disregulator') {
    const a = r * 1.22;
    return svgEl('polygon', { class: c, points: `${r2(cx)},${r2(cy - a)} ${r2(cx + a)},${r2(cy + a * 0.75)} ${r2(cx - a)},${r2(cy + a * 0.75)}` });
  }
  return svgEl('circle', { class: c, cx, cy, r });
}

export function roleIcon(role, size = 12) {
  return svgEl('svg', { class: 'role-icon', width: size, height: size, viewBox: `0 0 ${size} ${size}`, 'aria-hidden': 'true', focusable: 'false' },
    roleGlyph(role, size / 2, size / 2 + (role === 'disregulator' ? 0.8 : 0), size / 2 - 1.6));
}

/** One floating tooltip for every chart. Lines are strings or nodes, inserted as text. */
export const tip = (() => {
  let el = null;
  const ensure = () => {
    if (!el) { el = h('div', { class: 'viz-tip', role: 'tooltip', hidden: true }); document.body.appendChild(el); }
    return el;
  };
  return {
    show(ev, lines) {
      const t = ensure();
      t.replaceChildren(...lines.filter(x => x != null && x !== '').map((ln, i) => h('div', { class: i ? 'tip-line' : 'tip-title' }, ln)));
      t.hidden = false;
      const pad = 14;
      const box = t.getBoundingClientRect();
      let x = ev.clientX + pad;
      let y = ev.clientY + pad;
      if (x + box.width > window.innerWidth - 6) x = ev.clientX - box.width - pad;
      if (y + box.height > window.innerHeight - 6) y = ev.clientY - box.height - pad;
      t.style.left = Math.max(4, x) + 'px';
      t.style.top = Math.max(4, y) + 'px';
    },
    /** The tip above an element, at the pointer's x: it covers nothing under the element. Below it only when the
     * window has no room above. */
    above(ev, anchor, lines) {
      this.show(ev, lines);
      const t = ensure();
      const box = t.getBoundingClientRect();
      const at = anchor.getBoundingClientRect();
      const y = at.top - box.height - 6;
      t.style.top = (y >= 4 ? y : at.bottom + 6) + 'px';
    },
    hide() { if (el) el.hidden = true; },
  };
})();

/** Attach tooltip listeners to an element; lines() is called on every move. */
export function withTip(el, lines) {
  el.addEventListener('pointermove', ev => tip.show(ev, lines()));
  el.addEventListener('pointerleave', () => tip.hide());
  return el;
}

/** The same, with the tip above the element (tip.above). Over a child that carries its own title the tip hides, so
 * the child's words show alone. */
export function withTipAbove(el, lines) {
  el.addEventListener('pointermove', ev => {
    const own = ev.target instanceof Element && ev.target.closest('[title]');
    if (own && el.contains(own)) tip.hide(); else tip.above(ev, el, lines());
  });
  el.addEventListener('pointerleave', () => tip.hide());
  return el;
}

export const TIME_STEPS = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600, 7200];
export const COUNT_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000];
export function ticksFor(lo, hi, maxTicks, steps) {
  const span = hi - lo;
  if (!(span > 0)) return [lo];
  const step = steps.find(s => span / s <= maxTicks) || steps[steps.length - 1];
  const out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9 && out.length < 200; v += step) out.push(+v.toFixed(6));
  return out;
}
export function fmtTick(s) {
  if (s < 60) return `${+s.toFixed(2)}s`;
  const m = Math.floor(s / 60);
  const r = Math.round(s - m * 60);
  if (m < 60) return r ? `${m}m${String(r).padStart(2, '0')}` : `${m}m`;
  return `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}`;
}
