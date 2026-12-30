// Projects page: every saved project, newest first.
import {$, button, el, header, notice, post, request} from './common.js';

const STAGES = {part: ['Check the part', 'info'], review: ['Ready to review', 'info'], confirmed: ['Confirmed, not built', 'info'],
  failed: ['Build failed', 'bad'], model: ['Model ready', 'ok'], damaged: ['Cannot be read', 'bad']};
let projects = [], archived = false;

function card(project) {
  const [label, kind] = STAGES[project.stage], damaged = project.kind === 'damaged';
  const drawing = project.kind === 'session' ? `/api/sessions/${project.id}/drawing` : `/api/describe/${project.id}/drawing`;
  const date = project.updated ? new Date(project.updated * 1000).toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'}) : '';
  const title = damaged ? project.name : el('a', {href: `/project?${project.kind}=${project.id}`, textContent: project.name});
  const move = button(project.archived ? 'Restore' : 'Archive', async () => {
    move.disabled = true;
    try { Object.assign(project, await post(`/api/projects/${project.kind}/${project.id}`, {archived: !project.archived})); show(); }
    catch (error) { $('message').replaceChildren(notice(error.message, 'bad')); move.disabled = false; }
  }, 'btn quiet small', {ariaLabel: `${project.archived ? 'Restore' : 'Archive'} ${project.name}`});
  return el('article', {className: 'project'}, damaged ? null : el('img', {className: 'thumb', src: drawing, alt: '', loading: 'lazy'}),
    el('div', {className: 'body'}, el('h2', {}, title), el('div', {}, el('span', {className: `tag ${kind}`, textContent: label})),
      el('div', {className: 'meta'}, date, damaged ? null : move)));
}

function show() {
  const wanted = $('search').value.trim().toLowerCase(), count = projects.filter(p => p.archived).length;
  if (!count) archived = false;
  const shown = projects.filter(p => p.archived === archived && p.name.toLowerCase().includes(wanted));
  $('heading').textContent = archived ? 'Archived projects' : 'Projects';
  $('archive').hidden = !count; $('archive').textContent = archived ? 'Back to projects' : `Archived (${count})`;
  $('list').className = shown.length ? 'grid' : '';
  $('list').replaceChildren(...(shown.length ? shown.map(card) : [wanted ? el('div', {className: 'empty'}, el('h2', {textContent: `No project matches “${$('search').value.trim()}”`})) :
    el('div', {className: 'empty'}, el('h2', {textContent: 'No projects yet'}), el('p', {textContent: 'Start with a drawing or a photo of a sketch. You check every size before any CAD is built.'}),
      el('a', {className: 'btn primary', href: '/project', textContent: 'New project'}))]));
}
$('search').oninput = show;
$('archive').onclick = () => { archived = !archived; show(); };
header('Projects');
request('/api/projects').then(found => { projects = found; show(); }).catch(error => $('message').replaceChildren(notice(error.message, 'bad')));
