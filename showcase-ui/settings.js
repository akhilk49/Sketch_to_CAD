import {$, getConfig, header, notice, post} from './common.js';
header('Settings');
getConfig().then(config => {
  $('key').textContent = config.claude_configured ? 'Saved on this computer' : 'Not saved yet';
  $('model').textContent = config.claude_model; $('check').disabled = !config.claude_configured;
}).catch(error => { $('key').textContent = 'Unknown'; $('result').replaceChildren(notice(error.message, 'bad')); });
$('check').onclick = async () => {
  $('check').disabled = true; $('result').replaceChildren(notice('Checking…'));
  try { await post('/api/check-connection'); $('result').replaceChildren(notice('Connected. The key works.', 'ok')); }
  catch (error) { $('result').replaceChildren(notice(error.message, 'bad')); }
  $('check').disabled = false;
};
