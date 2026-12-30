// One project: drawing, part check, review, model. The address says which saved project is open.
import {$, askPaid, button, el, getConfig, header, mm, notice, post, postForm, request, working} from './common.js';
import {measure, VIEWS} from './measure.js';
import {colorOf, partForm} from './part.js';
import {solidworksPanel} from './solidworks.js';

const params = new URLSearchParams(location.search), sessionId = params.get('session'), descriptionId = params.get('description');
const STEPS = ['Drawing', 'Part', 'Review', 'Model'], SLOW = 'This can take up to 4 minutes. Keep this page open.';
const AXES = [['width_mm', 'Width X'], ['height_mm', 'Length Y'], ['depth_mm', 'Height Z']];
let project = null, pending = false;      // pending: edits on this page that are not saved yet
let step = 0, file = null, measured = null;                  // new project
let review = null, repairs = null, model = null, viewer = null, note = '';  // saved session
addEventListener('beforeunload', event => { if (pending) event.preventDefault(); });
const go = address => { pending = false; location.href = address; };
const isEstimate = item => item.text.trim().toUpperCase().startsWith('ESTIMATE');
const isChange = item => item.item_id.startsWith('repair_change_');

function panel(content, actions) { $('panel').replaceChildren(...content.filter(Boolean)); $('actions').replaceChildren(...actions.filter(Boolean)); $('actions').hidden = !actions.filter(Boolean).length; }
function fail(error) { $('panel').querySelector('.failure')?.remove(); const box = notice(error.message, 'bad'); box.classList.add('failure'); box.setAttribute('role', 'alert'); $('panel').prepend(box); $('panel').scrollTop = 0; }
async function attempt(action) { try { await action(); } catch (error) { fail(error); } }

function steps() {
  const reach = {1: project?.description_id && !descriptionId ? `/project?description=${project.description_id}` : null, 2: review && (() => showReview()), 3: model && (() => showModel())};
  $('steps').replaceChildren(...STEPS.map((name, i) => {
    const skipped = i === 1 && sessionId && !project?.description_id;
    const inside = [el('i', {textContent: skipped ? '–' : i < step ? '✓' : i + 1}), el('em', {textContent: name})], className = i === step ? 'now' : i < step && !skipped ? 'done' : '';
    const item = i === step || !reach[i] ? el('span', {className}, ...inside) : typeof reach[i] === 'string' ? el('a', {className, href: reach[i]}, ...inside) : el('button', {type: 'button', className, onclick: reach[i]}, ...inside);
    if (i === step) item.setAttribute('aria-current', 'step');
    return el('li', {}, item);
  }));
}

// ---- Stage: drawing (with optional marks) and 3D model ----
let sheet = null;
function showDrawing(source, marks = []) {
  const image = el('img', {src: source, alt: 'Your drawing'}), pane = $('drawing-pane');
  sheet = el('div', {className: 'sheet'}, image, ...marks.map(({id, label, box: [x0, y0, x1, y1], color}) => el('div', {className: color ? 'box' : 'box view', data: {id: id ?? ''},
    style: `left:${x0 * 100}%;top:${y0 * 100}%;width:${(x1 - x0) * 100}%;height:${(y1 - y0) * 100}%;--c:${color ?? ''}`}, el('b', {textContent: label}))));
  image.onload = fitSheet; image.onerror = () => pane.replaceChildren(notice('The drawing could not be shown.', 'bad'));
  pane.replaceChildren(sheet, el('div', {className: 'pane-tools'}, el('a', {className: 'btn small', href: source, target: '_blank', rel: 'noopener', textContent: 'Full size'})));
}
function fitSheet() {
  const image = sheet?.querySelector('img'), pane = $('drawing-pane');
  if (!image?.naturalWidth || !pane.clientWidth) return;
  const scale = Math.min((pane.clientWidth - 48) / image.naturalWidth, (pane.clientHeight - 112) / image.naturalHeight, 2);
  sheet.style.width = `${image.naturalWidth * scale}px`; sheet.style.height = `${image.naturalHeight * scale}px`;
}
new ResizeObserver(fitSheet).observe($('drawing-pane'));
function highlight(id) { for (const box of sheet?.querySelectorAll('.box:not(.view)') ?? []) { box.classList.toggle('dim', id != null && box.dataset.id !== id); box.classList.toggle('lit', box.dataset.id === id); } }
function show(what) {
  $('drawing-pane').hidden = what === 'model'; $('model-pane').hidden = what === 'drawing'; $('tabs').hidden = !model;
  for (const tab of $('tabs').children) tab.setAttribute('aria-pressed', tab.dataset.show === what);
}
for (const tab of $('tabs').children) tab.onclick = () => show(tab.dataset.show);
$('fit').onclick = () => viewer?.fit();
$('wire').onclick = () => $('wire').setAttribute('aria-pressed', !!viewer?.wireframe());
async function loadModel(saved) {
  model = {...saved, base: `/api/sessions/${sessionId}/exports/${saved.run}`};
  const {positions} = await request(`${model.base}/mesh`);
  try {
    show('both');
    viewer ??= (await import('./viewer.js')).createViewer($('viewport'));
    viewer.show(positions);
  } catch { $('viewport').replaceChildren(el('div', {className: 'pane', style: 'height:100%;padding:30px'}, notice('This browser cannot show 3D. The model itself is fine: use the downloads, or open the app in another browser.', 'warn'))); }
}

// ---- Step 1: choose a drawing ----
function chooseFile(next) {
  if (!next) return;
  if (!/\.(png|jpe?g)$/i.test(next.name)) return fail(new Error('Use a PNG or JPG image. Export a PDF page as an image first.'));
  if (next.size > 10 * 1024 * 1024) return fail(new Error('This image is larger than 10 MB. Save a smaller copy and try again.'));
  file = next; measured = null; pending = true;
  if (!$('name').value.trim()) $('name').value = next.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim().slice(0, 80);
  showDrawing(URL.createObjectURL(file)); showNew();
}
function dropZone() {
  const input = el('input', {type: 'file', accept: '.png,.jpg,.jpeg', onchange: () => chooseFile(input.files[0])});
  const zone = el('label', {className: 'drop'});
  zone.innerHTML = '<svg viewBox="0 0 44 44" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5h20l8 8v26H8z"/><path d="M28 5v8h8M22 33V19m-6 6 6-6 6 6"/></svg>';
  zone.append(el('strong', {textContent: 'Choose a drawing'}), el('span', {className: 'muted', textContent: 'or drop it here. PNG or JPG, up to 10 MB.'}), input);
  return zone;
}
for (const type of ['dragover', 'dragleave', 'drop']) addEventListener(type, event => {
  event.preventDefault();
  if (sessionId || descriptionId) return;
  document.querySelector('.drop')?.classList.toggle('over', type === 'dragover');
  if (type === 'drop') chooseFile(event.dataTransfer.files[0]);
});
async function send(url, title, sends) {
  if (!(await getConfig()).claude_configured) throw new Error('Add your Claude key in Settings first.');
  if (!await askPaid({title, sends})) return null;
  return working(url === '/api/describe' ? 'Claude is reading your drawing' : 'Claude is writing the CAD', SLOW, () =>
    postForm(url, {file, allow_api: 'true', name: $('name').value.trim(), measurements: measured && JSON.stringify(measured.request)}));
}
function showNew() {
  step = 0; steps();
  if (!file) {
    $('drawing-pane').replaceChildren(dropZone());
    return panel([el('h1', {textContent: 'New project'}), el('p', {className: 'muted', textContent: 'Turn a drawing or a sketch of one part into a real CAD model.'}),
      el('ul', {className: 'lines'}, ...['A clear image with sizes in millimetres works best.', 'Front, side and top views help most. A single 3D sketch works too, with more guessing.', 'Without any size on it, mark one size you know after you choose the image.'].map(textContent => el('li', {textContent})))], []);
  }
  const measuredText = measured && Object.entries(measured.result.views).map(([view, m]) => `${VIEWS[view]} ${m.width_mm} × ${m.height_mm} mm`).join(' · ');
  panel([el('h1', {textContent: 'Your drawing'}),
    el('div', {}, button('Choose another image', () => { file = null; measured = null; pending = false; showNew(); }, 'btn small')),
    el('section', {}, el('h3', {textContent: 'Rough sketch? Measure it'}),
      el('p', {className: 'muted small', textContent: measured ? `From your ${mm(measured.request.known_mm)} mm: ${measuredText}` : 'Mark one size you know and box each view. The app measures the outlines here, for free, and Claude uses them.'}),
      el('div', {className: 'row'}, button(measured ? 'Edit measurements' : 'Measure drawing', async () => { const next = await measure(file, measured); if (next) { measured = next; showNew(); } }, 'btn small'),
        measured && button('Remove', () => { measured = null; showNew(); }, 'btn quiet small'))),
    el('section', {}, el('h3', {textContent: 'What happens next'}), el('p', {className: 'muted small', textContent: 'Claude says what it sees: the parts, sizes and open questions. You correct that, and only then does it write the CAD. That takes two paid requests.'}))],
  [button('Read the drawing', () => attempt(async () => {
    const made = await send('/api/describe', 'Send this drawing to Claude?', `Sends the drawing${measured ? ' and your measurements' : ''} to Claude (Anthropic) in one request. You get back a description to check, not CAD.`);
    if (made) go(`/project?description=${made.description_id}`);
  }), 'btn primary wide'),
  button('Skip the check and write CAD now', () => attempt(async () => {
    const made = await send('/api/interpret', 'Write the CAD straight away?', `Sends the drawing${measured ? ' and your measurements' : ''} to Claude (Anthropic) in one request. Best for clear drawings with every size on them. You still review the result before anything is built.`);
    if (made) go(`/project?session=${made.session_id}`);
  }), 'btn quiet wide')]);
}

// ---- Step 2: check the description ----
function showPart(record) {
  step = 1; steps();
  const draft = structuredClone(record.description), boxes = () => showDrawing(`/api/describe/${descriptionId}/drawing`, [
    ...draft.views.map(v => ({label: v.kind.replace('_', ' '), box: v.box})),
    ...draft.components.flatMap((c, i) => c.seen_in.map(s => ({id: c.component_id, label: c.name, box: s.box, color: colorOf(i)})))]);
  let count = draft.components.length;
  const save = async () => { const next = await post(`/api/describe/${descriptionId}/revise`, {revision: record.revision, digest: record.digest, description: draft}); pending = false; return next; };
  const keep = button('Save changes', () => attempt(async () => showPart(await save())), 'btn wide', {hidden: true});
  const changed = () => { pending = true; keep.hidden = false; if (draft.components.length !== count) { count = draft.components.length; boxes(); } };
  boxes();
  panel([el('h1', {textContent: 'Is this your part?'}), el('p', {textContent: draft.summary}), ...partForm(draft, changed, highlight)],
    [keep, button('Write the CAD', () => attempt(async () => {
      if (pending) { showPart(await save()); return document.querySelector('#actions .primary').click(); }  // send exactly what was saved
      if (!(await getConfig()).claude_configured) throw new Error('Add your Claude key in Settings first.');
      if (!await askPaid({title: 'Write the CAD from this description?', sends: 'Sends the drawing and your checked description to Claude (Anthropic) in one request. You review the result before anything is built.'})) return;
      const made = await working('Claude is writing the CAD', SLOW, () => postForm('/api/interpret', {allow_api: 'true', description_id: descriptionId, description_revision: record.revision, description_digest: record.digest}));
      go(`/project?session=${made.session_id}`);
    }), 'btn primary wide')]);
}

// ---- Step 3: review the proposal ----
const canAsk = () => review.interpretation.geometry_ir.schema_version === '4' && review.interpretation.provider.startsWith('claude-script');
const asksLeft = () => repairs ? repairs.attempt_limit - repairs.attempts_used : 0;
/** Save the edits, then ask Claude for a new version. `ir` and `answers` are null when only a note is sent. */
async function askClaude(feedback, ir = null, answers = {}) {
  const edited = ir || Object.keys(answers).length;
  if (feedback.length > 2000) throw new Error('Shorten your note. All changes together can be at most 2,000 characters.');
  if (!await askPaid({title: 'Send these changes to Claude?', sends: `Sends the drawing, the current script and your changes to Claude (Anthropic) in one request. You get a new version to review. This uses 1 of the ${asksLeft()} changes left for this project.`})) return;
  try {
    if (edited) review = await post(`/api/sessions/${sessionId}/revise`, {geometry_ir: ir ?? review.interpretation.geometry_ir, answers});
    review = (await working('Claude is changing the model', SLOW, () => post(`/api/sessions/${sessionId}/repair`, {revision: review.revision, digest: review.digest, feedback, allow_api: true}))).review;
    note = ''; pending = false; project = await request(`/api/projects/session/${sessionId}`);
  } catch (error) {
    if (edited) error.message += ' Your edits are saved.';
    throw error;
  } finally {
    repairs = await request(`/api/sessions/${sessionId}/repair-status`).catch(() => null);
    showReview();
  }
}
const noteBox = placeholder => el('textarea', {maxLength: 1500, value: note, placeholder, ariaLabel: 'What should change'});
const leftText = () => !repairs ? 'The number of changes left could not be read. Refresh the page.' : asksLeft() ? `${asksLeft()} of ${repairs.attempt_limit} changes left for this project.` : 'No changes left for this project. Start a new project from the drawing to try again.';

async function build() {
  const made = await working('Building the CAD model', 'The app builds the solid, saves it and checks the files. This runs on your computer.', () => post(`/api/sessions/${sessionId}/generate`))
    .catch(async error => { project = await request(`/api/projects/session/${sessionId}`).catch(() => project); showReview(); if (!project.build_error) throw error; });
  if (!made) return;  // the review now shows the saved build error
  project = await request(`/api/projects/session/${sessionId}`);
  await loadModel({...made, revision: review.revision}); showModel();
}
function showReview() {
  step = 2; steps(); if (model) show('both');
  pending = false;
  const proposal = review.interpretation, ir = proposal.geometry_ir, script = ir.schema_version === '4';
  const estimates = new Set(proposal.assumptions.filter(isEstimate).map(a => a.field_pointer));
  const changes = proposal.assumptions.filter(isChange), assumptions = proposal.assumptions.filter(a => !isChange(a));
  const sizes = Object.fromEntries(AXES.map(([key, name]) => [key, el('input', {type: 'number', step: 'any', min: 0, value: ir[key] ?? '', ariaLabel: `${name}, mm`, oninput: refresh})]));
  const answers = Object.fromEntries(proposal.questions.map(q => [q.item_id, el('input', {value: review.answers[q.item_id] ?? '', maxLength: 2000, placeholder: 'Your answer', oninput: refresh})]));
  const wish = noteBox('e.g. the slot should go right through'); wish.oninput = () => { note = wish.value; refresh(); };
  const ticks = changes.map(() => el('input', {type: 'checkbox', onchange: refresh})), checked = el('input', {type: 'checkbox', onchange: refresh});

  const savedSizes = proposal.evidence.some(e => e.source === 'user_correction');  // typed by the user, not yet built by Claude
  const newSizes = () => AXES.filter(([key]) => (sizes[key].value === '' ? null : Number(sizes[key].value)) !== (ir[key] ?? null));
  const newAnswers = () => Object.fromEntries(Object.entries(answers).map(([id, i]) => [id, i.value.trim()]).filter(([id, v]) => v && v !== review.answers[id]));
  const editedIr = () => newSizes().length ? {...ir, ...Object.fromEntries(newSizes().map(([key]) => [key, sizes[key].value === '' ? null : Number(sizes[key].value)]))} : null;
  const feedback = () => [wish.value.trim(), newSizes().length && `I set these overall sizes: ${newSizes().map(([key, name]) => `${name} = ${sizes[key].value || 'unknown'} mm`).join(', ')}. Rebuild the model to them exactly.`,
    savedSizes && 'The overall sizes I saved are final. Rebuild the model to them exactly.',
    (Object.keys(newAnswers()).length || Object.keys(review.answers).length) && 'Apply my answers to your questions to the model.', 'Keep everything else as it is.'].filter(Boolean).join(' ');
  const saveOnly = () => attempt(async () => { review = await post(`/api/sessions/${sessionId}/revise`, {geometry_ir: editedIr() ?? ir, answers: newAnswers()}); project = await request(`/api/projects/session/${sessionId}`); showReview(); });

  function refresh() {
    const typed = newSizes().length || Object.keys(newAnswers()).length, edited = typed || wish.value.trim();
    pending = !!edited;
    const blocked = !review.ready_for_confirmation, built = model?.revision === review.revision, unsent = (savedSizes || Object.keys(review.answers).length) && !review.generation_allowed;
    const ask = canAsk() && button('Send changes to Claude', () => attempt(() => askClaude(feedback(), editedIr(), newAnswers())), `btn wide${edited ? ' primary' : ''}`, {disabled: !asksLeft()});
    let actions;
    if (edited) actions = [ask, typed && button('Save without sending', saveOnly, 'btn quiet wide'), typed && canAsk() && el('p', {className: 'muted small', textContent: 'Saving alone does not change the model. Only Claude can rebuild it to your sizes and answers.'})];
    else if (built) actions = [button('View the model', showModel, 'btn primary wide')];
    else if (review.generation_allowed) actions = [button(project.build_error ? 'Try building again' : 'Build the model', () => attempt(build), `btn wide${project.build_error ? '' : ' primary'}`)];
    else actions = [blocked && el('p', {className: 'small', textContent: proposal.questions.length ? 'Answer the open questions to go on.' : 'Fix the problems listed above to go on.'}),
      unsent && canAsk() && ask, el('label', {className: 'check'}, checked, 'I checked the sizes, answers and assumptions.'),
      button('Confirm and build', () => attempt(async () => {
        review = await post(`/api/sessions/${sessionId}/confirm`, {revision: review.revision, digest: review.digest, accepted_assumptions: proposal.assumptions.map(a => a.item_id), confirmed: true});
        await build();
      }), 'btn primary wide', {disabled: blocked || !checked.checked || !ticks.every(t => t.checked)})];
    const focus = document.activeElement === checked;
    $('actions').replaceChildren(...actions.filter(Boolean)); if (focus) checked.focus();
  }
  const others = review.blockers.filter(text => !text.startsWith('Unresolved question'));
  panel([el('h1', {textContent: review.generation_allowed ? 'Confirmed' : 'Check before building'}),
    project.build_error && notice(`The build failed: ${project.build_error.replace(/^CAD script failed: /, '')}`, 'bad'),
    project.build_error && canAsk() && asksLeft() > 0 && el('p', {className: 'small', textContent: 'Ask Claude to fix it: say so below and send. It gets this error automatically.'}),
    ...others.map(text => notice(text, 'warn')),
    el('p', {textContent: proposal.summary.replace(/^(AI REPAIR PROPOSAL|CORRECTED PROPOSAL): */, '')}),
    changes.length && el('section', {}, el('h3', {textContent: 'Claude changed these values'}), el('p', {className: 'muted small', textContent: 'Tick each one to accept it. To refuse one, type your own size below and send it.'}),
      ...changes.map((a, i) => el('label', {className: 'check'}, ticks[i], el('span', {textContent: a.text})))),
    proposal.questions.length && el('section', {}, el('h3', {textContent: `Questions from Claude (${proposal.questions.length})`}), ...proposal.questions.map(q => el('label', {className: 'field', textContent: q.text}, answers[q.item_id]))),
    el('section', {}, el('h3', {textContent: 'Overall size, mm'}), el('div', {className: 'sizes'}, ...AXES.map(([key, name]) => el('div', {}, el('label', {className: 'field', textContent: name}, sizes[key]), estimates.has('/' + key) && el('span', {className: 'tag warn', textContent: 'Estimate'})))),
      AXES.some(([key]) => estimates.has('/' + key)) && el('p', {className: 'muted small', textContent: 'An estimate is Claude’s guess. The drawing does not give that size.'})),
    assumptions.length && el('section', {}, el('h3', {textContent: `Assumptions (${assumptions.length})`}), el('ul', {className: 'lines'}, ...assumptions.map(a => el('li', {}, isEstimate(a) && el('span', {className: 'tag warn', textContent: 'Estimate'}), a.text.replace(/^\s*ESTIMATE:?\s*/i, ''))))),
    canAsk() && el('section', {}, el('h3', {textContent: 'Something wrong?'}), wish, el('p', {className: 'muted small', textContent: leftText()})),
    el('section', {className: 'more'}, el('h3', {textContent: 'Details'}),
      script && el('details', {}, el('summary', {textContent: 'How it will be modelled'}), el('p', {className: 'small', style: 'white-space:pre-wrap', textContent: ir.plan})),
      ir.shape_checks && el('details', {}, el('summary', {textContent: 'Shape checks'}), el('ul', {className: 'lines'}, ir.shape_checks.symmetry_x && el('li', {textContent: 'Symmetric about X = 0'}), ...(ir.shape_checks.sections ?? []).map(s => el('li', {textContent: `At Y ${mm(s.y_mm)} mm: ${mm(s.width_mm)} mm wide, ${mm(s.height_mm)} mm high`})))),
      el('details', {}, el('summary', {textContent: script ? 'CAD script' : 'Geometry data'}), el('pre', {textContent: script ? ir.code : JSON.stringify(ir, null, 1)})),
      proposal.evidence.length && el('details', {}, el('summary', {textContent: 'What Claude based this on'}), el('ul', {className: 'lines'}, ...proposal.evidence.map(e => el('li', {textContent: e.description})))),
      el('p', {className: 'muted small', textContent: `Version ${review.revision}`}))], []);
  $('actions').hidden = false; refresh();
}

// ---- Step 4: the built model ----
function showModel() {
  step = 3; steps(); show('both'); pending = false;
  const {base, report} = model, older = model.revision !== review.revision, match = model.drawing_fidelity;
  const link = (name, text, className = 'btn grow', props = {download: ''}) => el('a', {className, href: `${base}/${name}`, textContent: text, ...props});
  const views = Object.entries(match?.views ?? {}), scored = views.some(([, v]) => !v.error), open = {target: '_blank', rel: 'noopener'};
  const wish = noteBox('Say what does not match the drawing');
  const ask = button('Send to Claude', () => attempt(() => askClaude(wish.value.trim())), 'btn', {disabled: true});
  wish.oninput = () => { note = wish.value; pending = !!note.trim(); ask.disabled = !pending || !asksLeft(); }; wish.oninput();
  panel([el('h1', {textContent: 'Your model'}),
    older && notice(`This model is from version ${model.revision}. Version ${review.revision} is waiting for your review.`, 'warn'),
    older && button('Review the new version', showReview),
    el('div', {className: 'stats'}, ...[['Size X × Y × Z', report.cad.dimensions_mm.map(mm).join(' × ') + ' mm'], ['Volume', report.cad.volume_mm3.toLocaleString(undefined, {maximumFractionDigits: 1}) + ' mm³'], ['File checks', 'Passed']]
      .map(([name, value]) => el('div', {}, el('span', {textContent: name}), el('strong', {textContent: value})))),
    el('p', {className: 'muted small', textContent: 'The files are sound. That does not prove the shape is right: compare it with your drawing.'}),
    match && el('section', {}, el('h3', {textContent: 'Outline compared with the drawing'}),
      match.error || !views.length ? el('p', {className: 'muted small', textContent: `Could not be compared: ${match.error ?? 'no views'}`}) :
        el('div', {className: 'stats'}, ...views.map(([name, v]) => el('div', {}, el('span', {textContent: name}), el('strong', {textContent: v.error ? 'Not compared' : `${(v.iou * 100).toFixed(1)}% overlap, up to ${v.max_dev_mm} mm off`})))),
      el('p', {className: 'muted small', textContent: 'Outer outline only. Holes and inner lines are not compared.'}), scored && link('drawing_fidelity.png', 'See the overlay', 'btn small', open)),
    canAsk() && !older && el('section', {}, el('h3', {textContent: 'Something wrong?'}), wish, el('div', {className: 'row'}, ask, el('span', {className: 'muted small', textContent: leftText()}))),
    solidworksPanel(`${base}/solidworks`, () => older || !review.generation_allowed ? null : {revision: review.revision, digest: review.digest}),
    el('section', {className: 'more'}, el('details', {}, el('summary', {textContent: 'More files'}), el('ul', {className: 'lines'},
      ...[report.model_views && ['model_views.png', 'Pictures of the model', open], ['validation.json', 'Check report'], ['review_receipt.json', 'Record of what you confirmed']].filter(Boolean).map(([name, text, props]) => el('li', {}, link(name, text, '', props))))))],
  [el('div', {className: 'row'}, link('blank.step', 'Download STEP', 'btn primary grow'), link('blank.stl', 'Download STL')), el('p', {className: 'muted small', textContent: 'STEP opens in SolidWorks and other CAD. STL is for 3D printing and Blender, in millimetres.'})]);
}

// ---- Open the project named in the address ----
$('name').onchange = async () => {
  const name = $('name').value.trim();
  if (!project) return;
  if (!name) { $('name').value = project.name; return; }
  await attempt(async () => { project = await post(`/api/projects/${project.kind}/${project.id}`, {name}); $('name').value = project.name; document.title = `${project.name} · Sketch-to-CAD`; });
};
$('name').onkeydown = event => { if (event.key === 'Enter') $('name').blur(); };
header('Projects');
try {
  for (const id of [sessionId, descriptionId]) if (id && !/^[a-f0-9]{32}$/.test(id)) throw new Error('This project link is not valid.');
  if (!sessionId && !descriptionId) showNew();
  else {
    project = await request(sessionId ? `/api/projects/session/${sessionId}` : `/api/projects/description/${descriptionId}`);
    $('name').value = project.name; document.title = `${project.name} · Sketch-to-CAD`;
    if (!sessionId) showPart(await request(`/api/describe/${descriptionId}`));
    else {
      showDrawing(`/api/sessions/${sessionId}/drawing`);
      let latest;
      [review, repairs, latest] = await Promise.all([request(`/api/sessions/${sessionId}`), request(`/api/sessions/${sessionId}/repair-status`), request(`/api/sessions/${sessionId}/latest-model`)]);
      if (latest.run) await loadModel(latest);
      if (model?.revision === review.revision) showModel(); else showReview();
    }
  }
} catch (error) {
  steps(); panel([el('h1', {textContent: 'This project could not be opened'}), notice(error.message, 'bad'), el('a', {className: 'btn', href: '/', textContent: 'Back to projects'})], []);
}
