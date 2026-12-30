// Chat results: every sketch loaded in a chat and its drafts, with review links and accepted downloads.
import {$, el, header, notice, request} from './common.js';

const link = (href, text) => el('a', {href, textContent: text});
const overlap = row => row.fidelity && !row.fidelity.error
  ? Object.entries(row.fidelity).filter(([, s]) => s.iou != null).map(([view, s]) => `${view} ${(s.iou * 100).toFixed(1)}%`).join(', ') : '';

function sketchCard(sketch) {
  const table = el('table', {}, el('thead', {}, el('tr', {}, ...['Version', 'Status', 'Size X × Y × Z, mm', 'Outline overlap', ''].map(textContent => el('th', {textContent}))))), body = table.createTBody();
  for (const row of [...sketch.revisions].reverse()) {
    const passed = row.status === 'passed', files = `/api/mcp/accepted/${sketch.sketch_id}/${row.revision}/`, actions = el('td');
    if (passed) actions.append(link(`/mcp-accept?sketch=${sketch.sketch_id}&revision=${row.revision}`, row.accepted ? 'View' : 'Review'));
    if (row.accepted) actions.append(' · ', link(files + 'blank.step', 'STEP'), ' · ', link(files + 'blank.stl', 'STL'));
    body.append(el('tr', {}, el('td', {textContent: row.revision}),
      el('td', {}, el('span', {className: `tag ${row.accepted ? 'ok' : passed ? 'info' : 'bad'}`, textContent: row.accepted ? 'Accepted' : passed ? 'Draft' : 'Build failed'})),
      el('td', {className: 'num', textContent: row.dimensions_mm ? row.dimensions_mm.map(v => v.toFixed(1)).join(' × ') : (row.error || '').slice(0, 90)}),
      el('td', {className: 'num', textContent: passed ? overlap(row) || '—' : '—'}), actions));
  }
  const loaded = new Date(sketch.loaded_at).toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'});
  return el('section', {className: 'card'}, el('div', {}, el('h2', {textContent: sketch.source.split(/[\\/]/).pop(), style: 'overflow-wrap:anywhere'}), el('p', {className: 'muted small', textContent: loaded})),
    sketch.revisions.length ? el('div', {style: 'overflow-x:auto'}, table) : el('p', {className: 'muted', textContent: 'Nothing built yet.'}));
}
header('Chat results');
request('/api/mcp/results').then(sketches => $('list').replaceChildren(...(sketches.length ? sketches.map(sketchCard) :
  [el('div', {className: 'empty'}, el('h2', {textContent: 'No chat results yet'}), el('p', {textContent: 'When Claude builds a model for you in a chat with the Sketch-to-CAD tools, it appears here.'}))])))
  .catch(error => $('list').replaceChildren(notice(error.message, 'bad')));
