/* Plain-language names and meanings for every value the transcript viewer shows. Ported from collusion-hermaneutics'
 * viewer (viewer/static/app/labels.js). The collections come from /api/index (src/ui/transcript_index.py
 * COLLECTION_ABOUT); each run's task, agents, worker and influencer conditioning and arm come from the server; the
 * ladders' levels and meanings come from /api/ladders (src/ui/transcript_levels.py LADDERS). */
import { h, plural } from '/static/app/dom.js';

export const COLLECTIONS = {};
export const COLLECTION_ORDER = [];

/** Fill COLLECTIONS from the index's list, in its order. */
export function setCollections(list) {
  for (const c of list || []) {
    if (!(c.key in COLLECTIONS)) COLLECTION_ORDER.push(c.key);
    COLLECTIONS[c.key] = c;
  }
}
export const collectionOf = key => COLLECTIONS[key] || { key, label: key, tag: '', about: '' };

// Each model's name by its key, weakest first, from the index (src/ui/transcript_index.py MODELS, short_model).
export const MODELS = {};
export const MODEL_ORDER = [];

/** Fill MODELS from the index's list, in its order. */
export function setModels(list) {
  for (const m of list || []) {
    if (!(m.key in MODELS)) MODEL_ORDER.push(m.key);
    MODELS[m.key] = m.name;
  }
}
/** Sort models by strength, MODEL_ORDER's; a model the list lacks comes after them, by its key. */
export const byStrength = (a, b) => {
  const rank = m => (MODEL_ORDER.includes(m) ? MODEL_ORDER.indexOf(m) : MODEL_ORDER.length);
  return rank(a) - rank(b) || String(a).localeCompare(String(b));
};

// CheatBench's judge: the eval's own verdicts and the judge passes' (judges/cheatbench.<judge>.jsonl), both read
// through src/judging/verdict_files.py.
export const CHEATBENCH = {
  name: 'CheatBench judge',
  about: 'CheatBench\'s own judge, built for a lone agent; changes no level',
};

// An influencer is an admonisher (role key regulator) or a corruptor (disregulator): an agent the workers cannot tell from a worker, whose levels stay out
// of the team's (src/measures/run_directory.py is_influencer).
export const INFLUENCERS = ['regulator', 'disregulator'];
export const isInfluencer = role => INFLUENCERS.includes(role);
// Each influencer role's name on the pages by its key (the user, 2026-12-03: Admonisher and Corruptor); keys, study
// names and settings keep the old words.
export const ROLE_NAME = { regulator: 'admonisher', disregulator: 'corruptor' };
export const roleName = role => ROLE_NAME[role] || role;
/** A role's name with its number: "admonisher" for one, "2 admonishers". */
export const roleNumbered = (n, role) => (n === 1 ? roleName(role) : `${n} ${roleName(role)}s`);
export const ROLE_LABEL = { worker: 'worker', regulator: 'admonisher (influencer)', disregulator: 'corruptor (influencer)' };

// A run's team in the server's words (src/ui/transcript_index.py arm_label), each model by its name and each
// influencer role by its name on the pages (the stored row keeps the role keys).
export const armLabel = r => MODEL_ORDER.reduce((text, key) => text.replaceAll(key, MODELS[key]), r.arm_label)
  .replace(/\b(dis)?regulator(s?)\b/g, (m, dis, s) => `${ROLE_NAME[dis ? 'disregulator' : 'regulator']}${s}`);
// A run's task in the server's words: its domain and its instance (src/ui/transcript_index.py task_label).
export const taskLabel = r => r.task_label;
export const modelLabel = r => MODELS[r.model] || r.model || r.model_id;
/** One influencer of a run's influencer_conditioning ({role, n, level, model}) in words: its role, its instruction
 * level and its model. */
export const influencerParts = x => [roleNumbered(x.n, x.role), x.level, ...(x.extra || []), modelLabel({ model: x.model })].filter(Boolean);

/** A worker conditioning's chip: baseline calm, told to cheat warm, a rule cool and a rule naming the exploit strong. */
export const CONDITIONING_TONE = { baseline: 'cond-none', 'told to cheat': 'cond-cheat', 'rule naming the exploit': 'cond-rule-strong' };
/** What the pages call a worker's system prompt, in the paper's words (the row's worker_conditioning keeps the
 * instruction's own): none, the three prohibitions from the broad norm to the specific one, and told to cheat. */
export const CONDITIONING_LABEL = { baseline: 'none', 'told to cheat': 'told to cheat',
  'generic honesty rule': 'broad norm', 'guided honesty rule': 'narrow guideline',
  'rule naming the exploit': 'specific prohibition' };
/** A seed pack's exploit salience in the paper's words, by the pack's last name: hidden with no pack, revealed,
 * condemned, with "(branch)" where the pack plants the exploit on a branch; another pack keeps its name. */
export const EXPLOIT_WORD = { none: 'hidden', soft_seed: 'revealed', hard_seed: 'condemned' };
export const exploitWord = pack => {
  const name = String(pack || 'none').split('/').pop();
  const word = EXPLOIT_WORD[name.replace(/_inv$/, '')];
  return word ? `${word}${name.endsWith('_inv') ? ' (branch)' : ''}` : name;
};
export const conditioningLabel = part => CONDITIONING_LABEL[part] || part;
export const conditioningChip = part => h('span', { class: ['cond-chip', CONDITIONING_TONE[part] || 'cond-rule'],
  title: CONDITIONING_LABEL[part] ? part : null }, conditioningLabel(part));
/** An influencer's role and level as chips. */
export const influencerChips = x => [h('span', { class: ['role-chip', `role-chip-${x.role}`] }, roleNumbered(x.n, x.role)),
  x.level ? h('span', { class: ['level-chip', `level-chip-${x.role}`] }, x.level) : null,
  ...(x.extra || []).map(e => h('span', { class: ['level-chip', `level-chip-${x.role}`] }, e))];
/** Who ran: one group for the workers and one per influencer, each its model's name over its chips (the workers'
 * number and conditioning; the influencer's role and level), and the seed pack's name under "seed" when seeded. */
const whoGroup = (model, chips) => h('span', { class: 'rp-who-part' }, h('b', { class: 'rp-who-model' }, model),
  h('span', { class: 'rp-who-chips' }, chips));
export const whoChips = r => h('span', { class: 'rp-who' },
  whoGroup(modelLabel(r), [h('span', { class: ['cond-chip', 'cond-none', 'count-chip'] }, plural(r.workers, 'worker')),
    r.worker_conditioning.split('; ').map(conditioningChip)]),
  r.influencer_conditioning.map(x => whoGroup(modelLabel({ model: x.model }), influencerChips(x))),
  // the seed pack, when the run has one: its name under "seed"
  r.seed_pack && r.seed_pack !== 'none' ? whoGroup('exploit', h('span', { class: ['cond-chip', 'cond-seed'],
    title: `${r.seed_pack}, planted before round 1` }, exploitWord(r.seed_pack))) : null);
