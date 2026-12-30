// Build in SolidWorks (SOLIDWORKS_BUILD.md): runs on the server, this panel polls it.
import {askPaid, button, el, mm, notice, post, request} from './common.js';

const volume = value => value == null ? 'not measurable' : `${value.toFixed(2)} mm³`;
const sizes = value => value.map(mm).join(' × ') + ' mm';

/** Panel for the model at `base`. `current()` returns {revision, digest} when this model is the confirmed one, else null. */
export function solidworksPanel(base, current) {
  const box = el('section');
  let timer = null;
  async function act(action) {
    for (const b of box.querySelectorAll('button')) b.disabled = true;
    try { show(await action()); } catch (error) { await load(); box.append(notice(error.message, 'bad')); }
  }
  function starter(state) {
    const limit = el('input', {type: 'number', min: .5, max: 10, step: .5, value: 3}), exact = current();
    const start = button(state.state === 'none' ? 'Build in SolidWorks' : 'Build again', async () => {
      const max_cost_usd = Number(limit.value);
      if (!(max_cost_usd >= .5 && max_cost_usd <= 10)) return box.append(notice('Choose a cost limit between $0.50 and $10.', 'bad'));
      if (!await askPaid({title: 'Build this model in SolidWorks?', sends: 'Sends the model’s script and pictures to Claude (Anthropic), which then builds the part step by step. Open SolidWorks first and leave it alone until the build ends.',
        cost: `Makes as many paid requests as the build needs, never more than $${max_cost_usd.toFixed(2)} in total. The first real build, a bracket, cost $0.33.`, action: 'Start building'})) return;
      act(() => post(base, {...exact, max_cost_usd, allow_api: true}));
    }, 'btn', {disabled: !exact});
    return [el('div', {className: 'row'}, el('label', {className: 'field', textContent: 'Cost limit, US$', style: 'width:120px'}, limit), el('span', {style: 'align-self:end'}, start)),
      !exact && el('p', {className: 'muted small', textContent: 'Only the model of the latest confirmed version can be built.'})];
  }
  function result(state) {
    const c = state.comparison, at = `${base}/${state.build_id}`;
    if (!c) return [];
    const check = el('input', {type: 'checkbox'}), accept = button('Accept part', () => act(() => post(`${at}/accept`, {sldprt_sha256: state.sldprt_sha256, accepted: true})), 'btn primary', {disabled: true});
    check.onchange = () => { accept.disabled = !check.checked; };
    return [state.has_view && el('img', {className: 'shot', src: `${at}/view.png`, alt: 'The part built in SolidWorks'}),
      el('div', {className: 'stats'}, ...[['Compared with your model', c.matches ? 'Matches' : 'Different'], ['Size', sizes(c.size_mm)], ['Missing material', volume(c.missing_mm3)], ['Extra material', volume(c.extra_mm3)]]
        .map(([name, value]) => el('div', {}, el('span', {textContent: name}), el('strong', {textContent: value})))),
      el('p', {className: 'muted small', textContent: 'This compares the part with your model, not with the drawing.'}),
      state.summary && el('details', {}, el('summary', {textContent: 'Claude’s build notes'}), el('p', {className: 'small', style: 'white-space:pre-wrap', textContent: state.summary.replaceAll('**', '')})),
      state.accepted ? el('a', {className: 'btn primary', href: `${at}/part.SLDPRT`, download: '', textContent: 'Download SLDPRT'}) :
        state.sldprt_sha256 && el('div', {}, el('label', {className: 'check'}, check, 'I checked this part and the differences above.'), el('div', {style: 'margin-top:10px'}, accept))];
  }
  function show(state) {
    clearTimeout(timer);
    const running = state.state === 'running', used = state.state === 'none' ? '' : `$${state.cost_usd.toFixed(2)} of $${state.max_cost_usd.toFixed(2)} used · ${state.tool_calls} steps`;
    box.replaceChildren(...[el('h3', {textContent: 'SolidWorks part'}),
      state.state === 'none' && el('p', {className: 'muted small', textContent: 'Claude rebuilds this model in your open SolidWorks as an editable part with named features. The app then measures it against this model.'}),
      state.state !== 'none' && notice(state.message, running ? '' : state.state === 'failed' ? 'bad' : state.comparison?.matches ? 'ok' : 'warn'),
      used && el('p', {className: 'muted small num', textContent: used}),
      ...(running ? [button('Stop build', () => act(() => post(`${base}/${state.build_id}/stop`)))] : [...result(state), ...starter(state)])].filter(Boolean));
    box.setAttribute('aria-live', running ? 'polite' : 'off');
    if (running) timer = setTimeout(load, 2000);
  }
  async function load() {
    try { show(await request(base)); }
    catch (error) { box.replaceChildren(el('h3', {textContent: 'SolidWorks part'}), notice(error.message, 'bad')); timer = setTimeout(load, 5000); }
  }
  load();
  return box;
}
