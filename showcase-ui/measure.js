// Measuring tool: one known size and a box per view. The app measures the outlines on this computer (no AI).
import {$, button, el, notice, postForm} from './common.js';

export const VIEWS = {front: 'Front', right_side: 'Right side', left_side: 'Left side', top: 'Top'};
const COLORS = {front: '#1a5db4', right_side: '#17693f', left_side: '#9a5b00', top: '#a3265f'}, KNOWN = '#c2410c';
const clamp = (value, high) => Math.max(0, Math.min(high, Math.round(value * 10) / 10));

/** Opens the tool on `file`; resolves {request, result}, or null when cancelled. */
export function measure(file, saved) {
  return new Promise(resolve => {
    const image = new Image();
    let scale = 1, tool = 'known', known = [], boxes = {}, drag = null, measured = null, answer = null;
    const help = el('p', {}), result = el('div'), canvas = el('canvas', {ariaLabel: 'Drawing to measure'});
    const loupe = el('canvas', {id: 'loupe', width: 200, height: 200}); loupe.setAttribute('aria-hidden', 'true');
    const size = el('input', {type: 'number', min: 0, step: 'any'}), label = el('input', {maxLength: 80, placeholder: 'e.g. overall width'});
    const stage = el('div', {className: 'measure-stage'}, canvas);
    const go = button('Measure', run, 'btn'), use = button('Use these sizes', () => { answer = measured; dialog.close(); }, 'btn primary', {disabled: true});
    const tools = el('div', {className: 'tools', role: 'group', ariaLabel: 'What to mark'},
      ...Object.entries({known: 'Known size', ...VIEWS}).map(([key, text]) => el('button', {type: 'button', textContent: text, data: {tool: key}, onclick: () => { tool = key; refresh(); }})));
    const dialog = el('dialog', {className: 'measure', ariaLabel: 'Measure the drawing'},
      el('div', {className: 'measure-bar'}, el('h2', {textContent: 'Measure the drawing'}), tools,
        el('label', {className: 'field', textContent: 'Known size, mm'}, size), el('label', {className: 'field', textContent: 'What it measures'}, label),
        el('div', {className: 'buttons'}, button('Cancel', () => dialog.close()), go, use)),
      help, el('div', {className: 'measure-main'}, stage, el('div', {className: 'measure-side'}, loupe, result)));

    function refresh() {
      help.className = 'muted';
      help.textContent = tool === 'known'
        ? 'Click both ends of one size you know, ideally the longest, then type it above. Hold Alt for a slanted line.'
        : `Drag a box around the ${VIEWS[tool].toLowerCase()} view only. Drag again to replace it.`;
      for (const b of tools.children) {
        b.setAttribute('aria-pressed', b.dataset.tool === tool);
        b.classList.toggle('done', b.dataset.tool === 'known' ? known.length === 2 : !!boxes[b.dataset.tool]);
      }
      draw();
    }
    function fail(text) { help.className = 'notice bad'; help.textContent = text; }
    function changed() { measured = null; use.disabled = true; result.replaceChildren(); refresh(); }
    function draw() {
      const g = canvas.getContext('2d');
      g.clearRect(0, 0, canvas.width, canvas.height); g.drawImage(image, 0, 0, canvas.width, canvas.height);
      g.lineWidth = 2; g.font = '600 14px Segoe UI, Arial';
      for (const [view, b] of [...Object.entries(boxes), ...(drag ? [[tool, drag.box]] : [])]) {
        g.strokeStyle = g.fillStyle = COLORS[view]; g.strokeRect(b[0] * scale, b[1] * scale, (b[2] - b[0]) * scale, (b[3] - b[1]) * scale);
        g.fillText(VIEWS[view], b[0] * scale + 5, b[1] * scale + 17);
      }
      if (!known.length) return;
      const [a, b = a] = known.map(p => p.map(v => v * scale));
      g.strokeStyle = g.fillStyle = KNOWN; g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
      for (const p of [a, b]) { g.beginPath(); g.arc(...p, 4, 0, 7); g.fill(); }
      if (known.length === 2) g.fillText(`${size.value || '?'} mm`, (a[0] + b[0]) / 2 + 6, (a[1] + b[1]) / 2 - 6);
    }
    function fit() {
      scale = Math.min(stage.clientWidth / image.naturalWidth, stage.clientHeight / image.naturalHeight, 1.5);
      canvas.width = Math.round(image.naturalWidth * scale); canvas.height = Math.round(image.naturalHeight * scale); draw();
    }
    function at(event) {
      const r = canvas.getBoundingClientRect();
      return [clamp((event.clientX - r.left) / scale, image.naturalWidth), clamp((event.clientY - r.top) / scale, image.naturalHeight)];
    }
    function magnify([x, y]) {
      const g = loupe.getContext('2d'); g.imageSmoothingEnabled = false; g.fillStyle = '#fff'; g.fillRect(0, 0, 200, 200);
      g.drawImage(image, x - 25, y - 25, 50, 50, 0, 0, 200, 200);
      g.strokeStyle = KNOWN; g.beginPath(); g.moveTo(100, 0); g.lineTo(100, 200); g.moveTo(0, 100); g.lineTo(200, 100); g.stroke();
    }
    canvas.onpointerdown = event => {
      if (event.button) return;
      let p = at(event);
      if (tool !== 'known') { canvas.setPointerCapture(event.pointerId); drag = {start: p, box: [...p, ...p]}; return; }
      if (known.length === 2) known = [];
      if (known.length === 1 && !event.altKey) {  // nearly level or upright lines snap straight
        const [a] = known, dx = Math.abs(p[0] - a[0]), dy = Math.abs(p[1] - a[1]);
        if (dy <= dx * .06) p = [p[0], a[1]]; else if (dx <= dy * .06) p = [a[0], p[1]];
      }
      known.push(p); changed();
      if (known.length === 2) size.focus();
    };
    canvas.onpointermove = event => {
      const p = at(event); magnify(p);
      if (drag) { const s = drag.start; drag.box = [Math.min(s[0], p[0]), Math.min(s[1], p[1]), Math.max(s[0], p[0]), Math.max(s[1], p[1])]; draw(); }
    };
    canvas.onpointerup = () => {
      if (!drag) return;
      const b = drag.box; drag = null;
      if (b[2] - b[0] >= 20 && b[3] - b[1] >= 20) { boxes[tool] = b; changed(); } else { draw(); fail('That box is too small. Drag around the whole view.'); }
    };
    size.oninput = label.oninput = changed;

    function show() {
      const table = el('table'), row = (...cells) => { const tr = table.insertRow(); for (const c of cells) tr.insertCell().textContent = c; };
      row('View', 'Wide', 'Tall');
      for (const [view, m] of Object.entries(measured.result.views)) row(VIEWS[view], `${m.width_mm} mm`, `${m.height_mm} mm`);
      result.replaceChildren(...[table, el('p', {className: 'muted small', textContent: 'Scaled from the drawing, not exact. Check that they look right.'}),
        measured.result.known_length_px < 300 && notice('The known size is short on the image, so small clicking errors change every value. Use a longer one if you can.', 'warn')].filter(Boolean));
      use.disabled = false;
    }
    async function run() {
      const value = Number(size.value), views = Object.entries(boxes).map(([view, box]) => ({view, box}));
      if (known.length !== 2) return fail('Click both ends of the known size first.');
      if (!(value > 0)) return fail('Type the known size in mm.');
      if (!views.length) return fail('Box at least one view: Front, Side or Top.');
      const ask = {known_p1: known[0], known_p2: known[1], known_mm: value, known_label: label.value.trim(), views};
      go.disabled = true;
      try { measured = {request: ask, result: await postForm('/api/measure', {file, request: JSON.stringify(ask)})}; show(); }
      catch (error) { fail(error.message); }
      go.disabled = false;
    }
    const watch = new ResizeObserver(fit);
    dialog.addEventListener('close', () => { watch.disconnect(); URL.revokeObjectURL(image.src); dialog.remove(); resolve(answer); });
    image.onload = () => {
      document.body.append(dialog); dialog.showModal(); watch.observe(stage);
      if (saved) {
        known = [saved.request.known_p1, saved.request.known_p2]; boxes = Object.fromEntries(saved.request.views.map(v => [v.view, v.box]));
        size.value = saved.request.known_mm; label.value = saved.request.known_label; measured = saved; show();
      }
      refresh(); fit();
    };
    image.onerror = () => { URL.revokeObjectURL(image.src); resolve(null); };
    image.src = URL.createObjectURL(file);
  });
}
