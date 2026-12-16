// Chat results: every chat sketch and its draft revisions, with review links and accepted downloads.
const list = document.getElementById('list');
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const link = (href, text) => { const a = el('a', text); a.href = href; return a; };

function scores(row) {
  const parts = [];
  if (row.fidelity && !row.fidelity.error)
    for (const [view, s] of Object.entries(row.fidelity)) if (s.iou != null) parts.push(`${view.split(' ')[0]} IoU ${s.iou}`);
  if (row.perspective_stroke_distance_pct != null) parts.push(`stroke ${row.perspective_stroke_distance_pct}%`);
  if (row.perspective_edge_f1 != null) parts.push(`edge F1 ${row.perspective_edge_f1}`);
  return parts.join(' · ') || '—';
}

function render(sketches) {
  list.textContent = '';
  if (!sketches.length) { list.append(el('p', 'No chat sketches yet.', 'muted')); return; }
  for (const sketch of sketches) {
    const box = el('section', null, 'sketch');
    box.append(el('h2', sketch.source), el('p', `Loaded ${sketch.loaded_at.slice(0, 16).replace('T', ' ')} UTC · ${sketch.revisions.length} revision(s)`, 'muted'));
    const table = el('table');
    const head = table.insertRow();
    for (const t of ['Rev', 'Status', 'Size X × Y × Z (mm)', 'Scores', '']) head.append(el('th', t));
    for (const row of sketch.revisions) {
      const tr = table.insertRow();
      tr.insertCell().textContent = row.revision;
      const status = tr.insertCell();
      status.append(el('span', row.accepted ? 'accepted' : row.status, row.accepted ? 'accepted' : row.status === 'failed' ? 'failed' : ''));
      tr.insertCell().textContent = row.dimensions_mm ? row.dimensions_mm.map(v => v.toFixed(1)).join(' × ') : (row.error || '').slice(0, 90);
      tr.insertCell().textContent = row.status === 'passed' ? scores(row) : '—';
      const actions = tr.insertCell();
      if (row.status === 'passed') {
        actions.append(link(`/mcp-accept?sketch=${sketch.sketch_id}&revision=${row.revision}`, row.accepted ? 'View' : 'Review'));
        if (row.accepted) {
          const base = `/api/mcp/accepted/${sketch.sketch_id}/${row.revision}/`;
          actions.append(' · ', link(base + 'blank.step', 'STEP'), ' · ', link(base + 'blank.stl', 'STL'), ' · ',
                         link(base + 'acceptance_receipt.json', 'receipt'));
        }
      }
    }
    box.append(table);
    list.append(box);
  }
}

fetch('/api/mcp/results').then(r => r.json()).then(render)
  .catch(() => { list.textContent = 'Could not load chat results. Is the local app running?'; });
