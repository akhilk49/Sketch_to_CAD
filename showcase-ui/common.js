// Shared by every page: header, server requests, dialogs and small DOM helpers.
export const $ = id => document.getElementById(id);
export function el(tag, props = {}, ...children) {
  const {style, data, ...rest} = props, node = Object.assign(document.createElement(tag), rest);
  if (style) node.style.cssText = style;
  if (data) Object.assign(node.dataset, data);
  node.append(...children.filter(child => child != null && child !== false));
  return node;
}
export const button = (text, onclick, className = 'btn', props = {}) => el('button', {type: 'button', textContent: text, onclick, className, ...props});
export const notice = (text, kind = '') => el('div', {className: `notice ${kind}`, textContent: text});
export const mm = value => value == null ? '?' : String(Number(value.toFixed(3)));
export const COST = 'Usually $0.15 to $0.30, billed to your Claude API account.';

let config = null;
export async function getConfig(refresh = false) {
  if (!config || refresh) config = await request('/api/config');
  return config;
}

export async function request(url, options = {}, retried = false) {
  const headers = {...options.headers};
  if (options.method === 'POST') headers['X-Showcase-Token'] = (await getConfig()).token;
  let response, data;
  try { response = await fetch(url, {...options, headers}); }
  catch { throw new Error('The app is not answering. Check that it is still running in its terminal window, then try again.'); }
  try { data = await response.json(); } catch { data = {}; }
  // The app was restarted: its page token changed and the request was refused before anything ran.
  if (response.status === 403 && !retried) { await getConfig(true); return request(url, options, true); }
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `The app could not do that (error ${response.status}).`);
  return data;
}
export const post = (url, body = {}) => request(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
export const postForm = (url, fields) => {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) if (value != null && value !== '') form.set(key, value);
  return request(url, {method: 'POST', body: form});
};

function openDialog(content, className = '') {
  const dialog = el('dialog', {className}, ...content);
  document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove());
  dialog.showModal();
  return dialog;
}

/** Ask before a billed request. Resolves true only when the user presses the send button. */
export function askPaid({title, sends, cost = COST, action = 'Send to Claude'}) {
  return new Promise(resolve => {
    let agreed = false;
    const dialog = openDialog([el('h2', {textContent: title}), el('p', {textContent: sends}), el('p', {className: 'muted', textContent: cost}),
      el('div', {className: 'buttons'}, button('Cancel', () => dialog.close()),
        button(action, () => { agreed = true; dialog.close(); }, 'btn primary'))]);
    dialog.setAttribute('aria-label', title);
    dialog.addEventListener('close', () => resolve(agreed));
  });
}

/** Run a slow action behind a dialog that shows the elapsed time. Errors go to the caller. */
export async function working(title, note, action) {
  const time = el('p', {className: 'muted num', textContent: '0:00'}), started = Date.now();
  const dialog = openDialog([el('div', {className: 'spinner'}), el('h2', {textContent: title}), el('p', {className: 'muted', textContent: note}), time], 'working');
  dialog.addEventListener('cancel', event => event.preventDefault());
  const timer = setInterval(() => { const s = Math.floor((Date.now() - started) / 1000); time.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }, 500);
  const leave = event => event.preventDefault();
  addEventListener('beforeunload', leave);
  try { return await action(); }
  finally { clearInterval(timer); removeEventListener('beforeunload', leave); dialog.close(); }
}

const LOGO = '<svg viewBox="0 0 26 26" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M13 2.5 22.5 8v10.5L13 23.5 3.5 18.5V8Z" stroke="#1a5db4"/><path d="M3.5 8 13 13l9.5-5M13 13v10.5" stroke="#1a5db4"/></svg>';
export async function header(current) {
  const brand = el('a', {className: 'brand', href: '/'});
  brand.innerHTML = LOGO;
  brand.append(el('span', {textContent: 'Sketch-to-CAD'}));
  const nav = el('nav', {ariaLabel: 'Main'});
  for (const [name, href] of [['Projects', '/'], ['Chat results', '/mcp-results'], ['Settings', '/settings']]) {
    const link = el('a', {href, textContent: name});
    if (name === current) link.setAttribute('aria-current', 'page');
    nav.append(link);
  }
  const key = el('a', {className: 'key-state', href: '/settings'});
  $('top').append(brand, nav, key);
  try {
    const now = await getConfig();
    key.textContent = now.claude_configured ? 'Claude key saved' : 'Claude key needed';
    key.classList.toggle('missing', !now.claude_configured);
  } catch { key.textContent = 'App not answering'; key.classList.add('missing'); }
}
