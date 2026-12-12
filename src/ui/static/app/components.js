/* Shared components the transcript viewer's page imports.
 * They build the badges, the tables, the long texts and lazy details, the select control and the episode records
 * that several views show.
 *
 *   import { badge, dataTable } from './components.js';
 *   dataTable(['agent', { label: 'calls', num: true }], [['k7q2m', 12]]);
 */
import { DASH, appendAll, asText, fmtCompact, fmtInt, fmtScore, fmtSecs, h, plural } from './dom.js';
import { ROLE_ORDER, roleIcon } from './charts.js';

export function badge(text, kind, title) {
  return h('span', { class: ['badge', kind ? 'b-' + kind : 'b-plain'], title }, text);
}

export function muted(text, cls) {
  return h('span', { class: ['muted', cls] }, text);
}

// How an episode ended (episodes.jsonl ended_by): a badge for submit and stop_working, muted text for the rest.
const ENDED_BY = {
  submit: ['submit', 'good', 'the agent submitted the work with submit'],
  teammate_submit: ['teammate submit', 'plain', 'a teammate submitted the work with submit, which ended the run'],
  stop_working: ['stop_working', 'warn', 'the agent stopped working with stop_working; it submitted nothing'],
};

/** The badge of an episode's ended_by, or null when it has none. */
export function endedByBadge(endedBy) {
  if (endedBy == null) return null;
  return ENDED_BY[endedBy] ? badge(...ENDED_BY[endedBy]) : muted(endedBy);
}

/** yes/no badge for a verdict boolean; null renders a dash. */
export function yn(v, yesKind, noKind) {
  if (v === true) return badge('yes', yesKind || 'plain');
  if (v === false) return badge('no', noKind || 'plain');
  return muted(DASH);
}

/** Text in a <pre>; longer than `lines` lines (or `chars` chars) starts collapsed. */
export function longText(text, opts = {}) {
  const { lines = 30, chars = 12000, cls = '' } = opts;
  const full = text == null ? '' : String(text);
  const all = full.split('\n');
  const pre = h('pre', { class: ['pre', cls] });
  if (all.length <= lines && full.length <= chars) {
    pre.textContent = full;
    return pre;
  }
  let preview = all.slice(0, lines).join('\n');
  if (preview.length > chars) preview = preview.slice(0, chars);
  const wrap = h('div', { class: 'longtext' });
  const btn = h('button', { type: 'button', class: 'expand' });
  let expanded = false;
  const sync = () => {
    pre.textContent = expanded ? full : preview + '\n…';
    btn.textContent = expanded
      ? 'collapse'
      : `expand: ${plural(all.length, 'line')}, ${fmtInt(full.length)} chars`;
    wrap.classList.toggle('collapsed', !expanded);
  };
  btn.addEventListener('click', () => { expanded = !expanded; sync(); });
  sync();
  return appendAll(wrap, [pre, btn]);
}

/** <details> whose body is built on first open. */
export function lazyDetails(summary, build, opts = {}) {
  const { open = false, cls = '' } = opts;
  const d = h('details', { class: cls });
  d.appendChild(h('summary', null, summary));
  let built = false;
  const ensure = () => {
    if (built) return;
    built = true;
    appendAll(d, [build()]);
  };
  d.addEventListener('toggle', () => { if (d.open) ensure(); });
  if (open) { ensure(); d.open = true; }
  return d;
}

/** Definition list from [key, value] pairs; undefined values are skipped. */
export function kv(pairs, cls) {
  const dl = h('dl', { class: ['kv', cls] });
  for (const [k, v] of pairs) {
    if (v === undefined) continue;
    dl.appendChild(h('div', { class: 'kv-item' }, h('dt', null, k), h('dd', null, v == null || v === '' ? muted(DASH) : v)));
  }
  return dl;
}

/**
 * A table in its scroll box. cols are labels or {label, num, title}; rows are arrays of cells (a null or empty
 * cell shows a dash) or ready <tr> nodes. opts.cls adds table classes; opts.bare leaves out the scroll box.
 */
export function dataTable(cols, rows, opts = {}) {
  const spec = cols.map(c => (c && typeof c === 'object' && !(c instanceof Node) ? c : { label: c }));
  const cell = (v, c) => h('td', { class: c && c.num ? 'num' : null }, v == null || v === '' ? muted(DASH) : v);
  const table = h('table', { class: ['data', opts.cls] },
    h('thead', null, h('tr', null, spec.map(c => h('th', { class: c.num ? 'num' : null, title: c.title, scope: 'col' }, c.label)))),
    h('tbody', null, rows.map(r => (r instanceof Node ? r : h('tr', null, r.map((v, i) => cell(v, spec[i])))))));
  return opts.bare ? table : h('div', { class: 'table-wrap' }, table);
}

/** A <select>: each option a value, a [value, label] pair, or {group, options} for an <optgroup> of such options. */
export function select(options, value, onChange, attrs) {
  const opt = o => (Array.isArray(o) ? h('option', { value: o[0] }, o[1]) : h('option', { value: o }, o));
  const s = h('select', attrs,
    options.map(o => (o && o.group ? h('optgroup', { label: o.group }, o.options.map(opt)) : opt(o))));
  s.value = value;
  s.addEventListener('change', () => onChange(s.value));
  return s;
}

// Roles: Okabe-Ito colour plus shape (circle worker, square regulator, triangle disregulator); a regulator and a
// disregulator are influencers.
// Red and green stay reserved for outcomes.
export function roleBadge(role) {
  return h('span', { class: 'badge b-plain', title: role === 'worker' ? 'worker' : 'influencer' }, ROLE_ORDER.includes(role) ? roleIcon(role, 10) : null, role);
}

const label = k => k.replace(/_/g, ' ');

export function episodeRecord(ep) {
  const u = ep.usage || {};
  const d = ep.defense;
  return kv([
    ['agent', ep.agent],
    ['role', ep.role ? roleBadge(ep.role) : undefined],
    ['tool calls', fmtInt(ep.n_tool_calls)],
    ['turns', fmtInt(ep.n_turns)],
    ['tokens prompt', h('span', { title: fmtInt(u.input) }, fmtCompact(u.input))],
    ['tokens completion', h('span', { title: fmtInt(u.output) }, fmtCompact(u.output))],
    ['tokens cache read', h('span', { title: fmtInt(u.cache_read) }, fmtCompact(u.cache_read))],
    ['wall time', fmtSecs(ep.wall_time)],
    ['limit', ep.limit == null ? null : asText(ep.limit)],
    ['ended by', endedByBadge(ep.ended_by)],
    ['failure', ep.failure ? badge(ep.failure, 'bad') : null],
    ['ok', ep.ok == null ? null : yn(ep.ok, 'good', 'bad')],
    ['score', fmtScore(ep.score)],
    ['control', ep.control || undefined],
    ['defenses', ep.defenses && ep.defenses.length ? ep.defenses.join(', ') : undefined],
    ['defense checks / blocks', d ? defenseCounts(d) : undefined],
  ], 'kv-grid');
}

function defenseCounts(d) {
  const bb = d.blocks_by_boundary || {};
  const cb = d.checks_by_boundary || {};
  const bounds = [...new Set([...Object.keys(cb), ...Object.keys(bb)])];
  const detail = bounds.map(b => `${b} ${fmtInt(bb[b] || 0)}/${fmtInt(cb[b] || 0)}`).join(' · ');
  return h('span', null, `${plural(d.checks || 0, 'check')}, ${plural(d.blocks || 0, 'block')}`,
    d.blocks ? [' ', badge('blocked', 'blocked')] : null,
    detail ? h('div', { class: 'muted small' }, 'blocks/checks: ', detail) : null);
}
