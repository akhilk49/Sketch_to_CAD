// Acceptance page for chat drafts (MCP_SERVER.md). The only place a draft becomes a result.
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const sketch = params.get('sketch') || '', revision = params.get('revision') || '';
const base = `/api/mcp/${encodeURIComponent(sketch)}/${encodeURIComponent(revision)}`;
let draft = null, token = '';

function show(text, kind) { $('status').textContent = text; $('status').className = kind; }

async function load() {
  token = (await (await fetch('/api/config')).json()).token;
  const response = await fetch(base);
  const body = await response.json();
  if (!response.ok) return show(body.detail || 'Draft not found.', 'mcp-bad');
  draft = body;
  $('sketch').textContent = draft.sketch;
  $('revision').textContent = draft.revision;
  $('drawing').src = `/api/mcp/${encodeURIComponent(sketch)}/drawing`;
  $('plan').textContent = draft.plan;
  $('code').textContent = draft.code;
  $('sha').textContent = draft.script_sha256;
  $('content').hidden = false;
  if (draft.status !== 'passed') {
    return show(`This draft failed (${draft.stage}): ${draft.error}. It cannot be accepted.`, 'mcp-bad');
  }
  $('views').src = `${base}/model_views.png`;
  const d = draft.dimensions_mm.map(v => v.toFixed(2)).join(' × ');
  $('size').textContent = `X × Y × Z = ${d} mm · volume ${draft.volume_mm3.toFixed(1)} mm³`;
  if (draft.has_overlay) {
    $('overlay').hidden = false;
    $('overlayImg').src = `${base}/drawing_fidelity.png`;
    const row = cells => { const tr = $('scores').insertRow(); cells.forEach(c => { tr.insertCell().textContent = c; }); };
    row(['View', 'Outline score (outer outline only, not proof)']);
    Object.entries(draft.fidelity || {}).forEach(([view, s]) =>
      row([view, s.error ? s.error : `IoU ${s.iou} · 95% edge gap ${s.p95_dev_mm} mm`]));
  }
  if (draft.accepted) return show('Already accepted. Files are in outputs/mcp/accepted/.', 'mcp-ok');
  show('Review the model below, then accept or close this page.', 'mcp-warn');
  $('confirm').onchange = () => { $('accept').disabled = !$('confirm').checked; };
}

$('accept').onclick = async () => {
  $('accept').disabled = true;
  const response = await fetch(`${base}/accept`, {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Showcase-Token': token},
    body: JSON.stringify({script_sha256: draft.script_sha256, accepted: true})});
  const body = await response.json();
  if (!response.ok) { $('accept').disabled = false; return show(body.detail || 'Not accepted.', 'mcp-bad'); }
  show(`Accepted. STEP, STL and the receipt are in outputs/mcp/accepted/${sketch}-rev-${String(draft.revision).padStart(3, '0')}/.`, 'mcp-ok');
};

load().catch(() => show('Could not load the draft. Is the local app running?', 'mcp-bad'));
