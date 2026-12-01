const stage = document.querySelector('main');
const output = document.querySelector('output');
const progress = document.querySelector('progress');
const buttons = [...document.querySelectorAll('button[data-action]')];
let current;
let inFlight = false;

function state(name) {
  document.body.dataset.state = name;
  for (const button of buttons) {
    const undo = button.dataset.action === 'undo';
    button.disabled = undo ? !(current?.done && ['ready', 'done'].includes(name)) : name !== 'ready';
  }
}

function zoom(on) {
  for (const img of stage.querySelectorAll('img')) {
    img.style.setProperty('--native', img.naturalWidth / devicePixelRatio + 'px');
  }
  stage.classList.toggle('inspect', on);
  document.querySelector('[data-action="zoom"]').setAttribute('aria-pressed', String(on));
}

const paint = () => new Promise(resolve => requestAnimationFrame(resolve));

async function show(data) {
  current = data;
  progress.max = data.total;
  progress.value = data.done;
  zoom(false);
  if (data.ranking) {
    stage.replaceChildren();
    output.textContent = ['Saved · BT log-odds', ...data.ranking.map(
      ([name, score]) => name + '   ' + score.toFixed(3)
    )].join('\n');
    return 'done';
  }
  output.textContent = '';
  const cells = await Promise.all(data.images.map(async (url, index) => {
    const img = new Image();
    img.alt = index === 0 ? 'Left candidate' : index === data.images.length - 1 ? 'Right candidate' : 'Reference';
    img.src = url;
    await img.decode();
    const cell = document.createElement('figure');
    cell.append(img);
    return cell;
  }));
  stage.replaceChildren(...cells);
  await paint();
  await paint();
  return 'ready';
}

async function update(action) {
  if (inFlight) return;
  inFlight = true;
  state('loading');
  try {
    let response;
    if (action) {
      response = await fetch('/action', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ticket: current.ticket, action})
      });
    }
    if (!action || response.status === 409) response = await fetch('/trial', {cache: 'no-store'});
    if (!response.ok) throw Error('Request failed');
    const next = await show(await response.json());
    // Publishing ready is the last step. Even a mutation observer can vote immediately.
    inFlight = false;
    state(next);
  } catch {
    inFlight = false;
    output.textContent = 'Could not confirm session state. Press Enter or reload to resume.';
    state('error');
  }
}

function act(action) {
  const phase = document.body.dataset.state;
  if (inFlight || document.hidden) return;
  if (action === 'undo' && current?.done && ['ready', 'done'].includes(phase)) update(action);
  else if (phase === 'ready' && action === 'zoom') zoom(!stage.classList.contains('inspect'));
  else if (phase === 'ready' && ['left', 'right', 'tie'].includes(action)) update(action);
}

for (const button of buttons) button.onclick = () => act(button.dataset.action);
stage.onclick = event => { if (event.target.tagName === 'IMG') act('zoom'); };
window.addEventListener('resize', () => { if (stage.classList.contains('inspect')) zoom(true); });
const shortcuts = new Map(Object.entries({
  a: 'left', arrowleft: 'left', b: 'right', arrowright: 'right',
  t: 'tie', ' ': 'tie', '3': 'tie', u: 'undo', backspace: 'undo', z: 'zoom'
}));
window.addEventListener('keydown', event => {
  if (event.repeat || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key === 'Enter' && document.body.dataset.state === 'error') return update();
  const action = shortcuts.get(event.key.toLowerCase());
  if (action) {
    event.preventDefault();
    act(action);
  }
});
update();
