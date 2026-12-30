// Step 2: Claude's description of the part, which the user corrects before any CAD is written.
import {button, el} from './common.js';

const SOURCES = {dimensioned: 'On drawing', scaled: 'Measured', estimated: 'Estimate', unknown: 'Unknown'};
const ROLES = {main_body: 'Main body', added: 'Added', cut: 'Cut out', edge_treatment: 'Edge'};
const METHODS = ['extrude', 'revolve', 'loft', 'sweep', 'box', 'cylinder', 'sphere', 'shell', 'hole', 'pocket', 'slot', 'fillet', 'chamfer', 'other'];
const PALETTE = ['#1a5db4', '#17693f', '#9a5b00', '#a3265f', '#0e7490', '#5b4bb5', '#b0361c', '#4d6b12'];
export const colorOf = index => PALETTE[index % PALETTE.length];

const field = (label, input) => el('label', {className: 'field', textContent: label}, input);
function text(value, set, props = {}) { const i = el('input', {value: value ?? '', ...props}); i.oninput = () => set(i.value); return i; }
function number(value, set, props = {}) { const i = el('input', {type: 'number', step: 'any', min: 0, value: value ?? '', ...props}); i.oninput = () => set(i.value === '' ? null : Number(i.value)); return i; }
function choice(options, value, set, props = {}) {
  const s = el('select', props, ...options.map(([v, t]) => el('option', {value: v, textContent: t})));
  s.value = value; s.onchange = () => set(s.value); return s;
}
/** A value and where it came from. Typing a value for an unknown size makes it an estimate the user accepted. */
function sized(size, changed, name) {
  const source = choice(Object.entries(SOURCES), size.source, v => { size.source = v; changed(); }, {ariaLabel: `${name}: where it comes from`});
  const value = number(size.value_mm, v => { size.value_mm = v; if (v !== null && size.source === 'unknown') { size.source = 'estimated'; source.value = 'estimated'; } changed(); }, {ariaLabel: `${name}, mm`});
  return [value, source];
}

/** Editable form for `draft` (edited in place). `changed` runs on every edit, `highlight(id|null)` marks a component on the drawing. */
export function partForm(draft, changed, highlight) {
  const list = el('div'), open = new Set(draft.components.filter(c => c.confidence === 'low').map(c => c.component_id));
  function components() {
    list.replaceChildren(...draft.components.map((c, index) => {
      const label = el('span', {className: 'label', textContent: c.name || 'New component'});
      const edit = (key, v) => { c[key] = v; changed(); };
      const parents = [['', 'Nothing'], ...draft.components.filter(o => o !== c).map(o => [o.component_id, o.name || o.component_id])];
      const summary = el('summary', {}, el('span', {className: 'swatch', style: `--c:${colorOf(index)}`}), label, c.confidence === 'low' && el('span', {className: 'tag warn', textContent: 'Check this'}));
      const box = el('details', {className: 'part', open: open.has(c.component_id)}, summary, el('div', {},
        field('Name', text(c.name, v => { label.textContent = v || 'New component'; edit('name', v); }, {maxLength: 120})),
        el('div', {className: 'two'}, field('Type', choice(Object.entries(ROLES), c.role, v => edit('role', v))), field('Made by', choice(METHODS.map(m => [m, m[0].toUpperCase() + m.slice(1)]), c.method, v => edit('method', v)))),
        field('Sits on or is cut from', choice(parents, c.parent ?? '', v => edit('parent', v || null))),
        ...c.sizes.map((size, i) => el('div', {className: 'size-row'}, text(size.name, v => { size.name = v; changed(); }, {placeholder: 'Size name', maxLength: 80, ariaLabel: 'Size name'}), ...sized(size, changed, size.name || 'Size'),
          button('×', () => { c.sizes.splice(i, 1); components(); changed(); }, 'btn quiet small', {ariaLabel: `Remove size ${size.name}`}))),
        field('Position', text(c.relations, v => edit('relations', v), {maxLength: 600, placeholder: 'e.g. centred, 15 mm from the left end'})),
        field('Notes', text(c.notes, v => edit('notes', v), {maxLength: 800})),
        el('div', {className: 'row'}, c.sizes.length < 40 && button('Add size', () => { c.sizes.push({name: '', value_mm: null, source: 'estimated'}); components(); changed(); }, 'btn small'),
          draft.components.length > 1 && button('Remove component', () => {
            draft.components.splice(index, 1);
            for (const o of draft.components) if (o.parent === c.component_id) o.parent = null;
            components(); changed();
          }, 'btn small'))));
      box.ontoggle = () => { if (box.open) open.add(c.component_id); else open.delete(c.component_id); };
      box.onmouseenter = box.onfocusin = () => highlight(c.component_id);
      box.onmouseleave = box.onfocusout = () => highlight(null);
      return box;
    }));
  }
  components();
  const add = button('Add a missing component', () => {
    if (draft.components.length >= 24) return;
    let n = draft.components.length + 1;
    while (draft.components.some(c => c.component_id === `user${n}`)) n++;
    draft.components.push({component_id: `user${n}`, name: '', role: 'added', method: 'other', parent: draft.components.find(c => c.role === 'main_body')?.component_id ?? null,
      sizes: [], relations: '', seen_in: [], confidence: 'high', notes: 'Added by user'});
    open.add(`user${n}`); components(); changed(); list.lastChild.querySelector('input').focus();
  }, 'btn small');
  const wall = field('Wall, mm', number(draft.wall_mm, v => { draft.wall_mm = v; changed(); }));
  wall.hidden = draft.hollow === 'solid';
  return [
    draft.questions.length && el('section', {}, el('h3', {textContent: `Questions from Claude (${draft.questions.length})`}),
      ...draft.questions.map(q => field(q.text, text(q.answer, v => { q.answer = v; changed(); }, {maxLength: 800, placeholder: 'Your answer'})))),
    el('section', {}, el('h3', {textContent: 'Overall size, mm'}), el('div', {className: 'sizes'},
      ...[['width_mm', 'Width X'], ['height_mm', 'Length Y'], ['depth_mm', 'Height Z']].map(([key, name]) => { const [value, source] = sized(draft.overall[key], changed, name); source.style.marginTop = '6px'; return el('div', {}, field(name, value), source); })),
      el('div', {className: 'two'}, field('Solid or hollow', choice([['solid', 'Solid'], ['hollow', 'Hollow'], ['unsure', 'Not sure']], draft.hollow, v => { draft.hollow = v; wall.hidden = v === 'solid'; if (v === 'solid') { draft.wall_mm = null; wall.querySelector('input').value = ''; } changed(); })), wall)),
    el('section', {}, el('h3', {textContent: 'Components'}), el('p', {className: 'muted small', textContent: 'Point at one to see where Claude found it. The boxes are approximate.'}), list, add),
  ].filter(Boolean);
}
