// Review of one chat draft (MCP_SERVER.md). The only place a draft becomes a result.
import {$, button, el, header, notice, post, request} from './common.js';

const params = new URLSearchParams(location.search), sketch = encodeURIComponent(params.get('sketch') || ''), revision = encodeURIComponent(params.get('revision') || '');
const base = `/api/mcp/${sketch}/${revision}`, files = `/api/mcp/accepted/${sketch}/${revision}`;
const say = (text, kind) => $('message').replaceChildren(notice(text, kind));
const downloads = () => el('div', {className: 'row'}, ...[['blank.step', 'Download STEP', 'btn primary'], ['blank.stl', 'Download STL', 'btn'], ['acceptance_receipt.json', 'Acceptance record', 'btn quiet']]
  .map(([name, textContent, className]) => el('a', {href: `${files}/${name}`, textContent, className})));

function decision(draft) {
  const box = el('section', {className: 'card'}, el('h2', {textContent: draft.accepted ? 'Accepted' : 'Is this the part you want?'}));
  if (draft.accepted) { box.append(downloads()); return box; }
  const check = el('input', {type: 'checkbox'}), accept = button('Accept this version', async () => {
    accept.disabled = true;
    try {
      await post(`${base}/accept`, {script_sha256: draft.script_sha256, accepted: true});
      say('Accepted. You can download it now.', 'ok'); box.replaceWith(decision({...draft, accepted: true}));
    } catch (error) { say(error.message, 'bad'); accept.disabled = false; }
  }, 'btn primary', {disabled: true});
  check.onchange = () => { accept.disabled = !check.checked; };
  box.append(el('p', {className: 'muted', textContent: 'Claude built this draft in a chat without your review. The file checks passed, but they do not prove that it matches your sketch.'}),
    el('label', {className: 'check'}, check, 'I reviewed this version and accept it as my result.'), el('div', {}, accept));
  return box;
}
async function load() {
  const draft = await request(base), code = el('details', {}, el('summary', {textContent: 'CAD script'}), el('pre', {textContent: draft.code}), el('p', {className: 'muted small'}, 'SHA-256 ', el('code', {textContent: draft.script_sha256})));
  $('title').textContent = `${draft.sketch.split(/[\\/]/).pop()}, version ${draft.revision}`;
  const plan = el('section', {className: 'card'}, el('h2', {textContent: 'How it was modelled'}), el('p', {style: 'white-space:pre-wrap', textContent: draft.plan}), code);
  const drawing = el('img', {src: `/api/mcp/${sketch}/drawing`, alt: 'Your sketch'});
  if (draft.status !== 'passed') { say(`This draft could not be built, so it cannot be accepted. ${draft.error}`, 'bad'); $('content').append(el('section', {className: 'card'}, el('div', {className: 'pair'}, drawing)), plan); return; }
  const viewport = el('div', {className: 'viewport'}), scores = Object.entries(draft.fidelity || {}).filter(([name]) => name !== 'error');
  $('content').append(...[
    el('section', {className: 'card'}, el('h2', {textContent: '3D model'}), el('div', {className: 'model-box'}, viewport), el('p', {className: 'muted small', textContent: 'Drag to turn, scroll to zoom, right-drag to move.'}),
      el('div', {className: 'stats'}, el('div', {}, el('span', {textContent: 'Size X × Y × Z'}), el('strong', {textContent: draft.dimensions_mm.map(v => v.toFixed(2)).join(' × ') + ' mm'})), el('div', {}, el('span', {textContent: 'Volume'}), el('strong', {textContent: `${draft.volume_mm3.toFixed(1)} mm³`})))),
    el('section', {className: 'card'}, el('h2', {textContent: 'Sketch and model'}), el('div', {className: 'pair'}, drawing, el('img', {src: `${base}/model_views.png`, alt: 'Four views of the model'}))),
    draft.has_overlay && el('section', {className: 'card'}, el('h2', {textContent: 'Outline compared with the sketch'}), el('p', {className: 'muted small', textContent: 'Red is only in the sketch, blue only in the model. Holes and inner lines are not compared.'}),
      el('div', {className: 'stats'}, ...scores.map(([view, s]) => el('div', {}, el('span', {textContent: view}), el('strong', {textContent: s.error ? 'Not compared' : `${(s.iou * 100).toFixed(1)}% overlap`})))), el('img', {className: 'shot', src: `${base}/drawing_fidelity.png`, alt: 'Outline overlay'})),
    plan, decision(draft)].filter(Boolean));
  try { (await import('./viewer.js')).createViewer(viewport).show((await request(`${base}/mesh`)).positions); }
  catch { viewport.replaceChildren(notice('The 3D view is not available here. The pictures below show the same model.', 'warn')); }
}
header('Chat results');
load().catch(error => say(error.message, 'bad'));
