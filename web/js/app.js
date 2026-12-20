const offline = location.protocol === 'file:';
let readOnly = false;
const app = document.querySelector('#app');
const toast = document.querySelector('#toast');
const homeButton = document.querySelector('#homeButton');
const exportButton = document.querySelector('#exportButton');
const logoutButton = document.querySelector('#logoutButton');
const deleteModal = document.querySelector('#deleteModal');
const cancelDelete = document.querySelector('#cancelDelete');
const confirmDelete = document.querySelector('#confirmDelete');
let state,
  tournaments = [],
  currentId = null,
  deleteId = null,
  view = 'login',
  dirty = false,
  editingSaved = false;
const showToast = (message, error = false) => {
  toast.textContent = message;
  toast.className = `toast show${error ? ' error' : ''}`;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => (toast.className = 'toast'), 2400);
};
async function api(path, options = {}) {
  const response = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...options });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && path !== '/api/access') renderLogin();
    throw new Error(data.error || '操作失败');
  }
  return data;
}
async function load() {
  try {
    const session = await api('/api/session');
    if (!session.authenticated) return renderLogin();

    await enterLobby(session);
  } catch (error) {
    renderLogin();
    showToast(error.message, true);
  }
}
async function enterLobby(session) {
  readOnly = Boolean(session.read_only);
  await loadTournaments();
  const requested = new URLSearchParams(location.search).get('tournament');
  if (requested && tournaments.some((item) => item.id === Number(requested)))
    await openTournament(Number(requested));
  else renderDashboard();
}

function setView(nextView) {
  view = nextView;
  toast.className = 'toast';
  dirty = false;
  window.scrollTo(0, 0);
  homeButton.hidden = !['setup', 'tournament'].includes(view);
  exportButton.hidden = offline || view !== 'tournament';
  logoutButton.hidden = offline || view === 'login';
}

function renderLogin() {
  deleteModal.hidden = true;
  setView('login');
  app.replaceChildren(document.querySelector('#loginView').content.cloneNode(true));
  document.querySelector('#loginForm').onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button');
    button.disabled = true;
    try {
      const session = await api('/api/access', {
        method: 'POST',
        body: JSON.stringify({ code: form.elements.code.value }),
      });
      await enterLobby(session);
      showToast(session.name ? '欢迎您，' + session.name : '登录成功');
    } catch (error) {
      document.querySelector('#loginError').textContent = error.message;
      button.disabled = false;
    }
  };
}
async function loadTournaments() {
  tournaments = (await api('/api/tournaments')).tournaments;
}
function renderDashboard() {
  state = null;
  currentId = null;
  setView('dashboard');
  if (!offline) history.replaceState(null, '', location.pathname);
  app.innerHTML = dashboardMarkup(tournaments, readOnly, offline);
  document.querySelector('#createTournament')?.addEventListener('click', renderSetup);
  document.querySelectorAll('[data-open]').forEach((button) =>
    button.addEventListener('click', () => {
      openTournament(Number(button.dataset.open)).catch((error) => showToast(error.message, true));
    }),
  );
  document
    .querySelectorAll('[data-delete]')
    .forEach((button) => button.addEventListener('click', () => askDelete(Number(button.dataset.delete))));
}
async function openTournament(id) {
  state = await api(`/api/state?id=${id}`);
  currentId = id;
  if (!offline) history.replaceState(null, '', `?tournament=${id}`);
  renderTournament();
}
function renderSetup() {
  setView('setup');
  app.replaceChildren(document.querySelector('#setupView').content.cloneNode(true));
  const form = document.querySelector('#setupForm');
  const textarea = form.elements.teams;
  const updateCount = () =>
    (document.querySelector('#lineCount').textContent =
      `${textarea.value.split('\n').filter((line) => line.trim()).length} 支队`);
  textarea.addEventListener('input', updateCount);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const teams = textarea.value
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [name, ...rest] = line.split('|');
        return { name: name.trim(), players: rest.join('|').trim() };
      });
    const button = form.querySelector('button[type=submit]');
    button.disabled = true;
    try {
      state = await api('/api/tournaments', {
        method: 'POST',
        body: JSON.stringify({
          name: form.elements.name.value,
          rounds_total: Number(form.elements.rounds.value),
          first_pairing: form.elements.pairing.value,
          teams,
        }),
      });
      currentId = state.id;
      if (!offline) history.replaceState(null, '', `?tournament=${currentId}`);
      renderTournament();
      showToast('首轮编排已生成');
    } catch (error) {
      showToast(error.message, true);
      button.disabled = false;
    }
  });
}
function renderTournament(editSaved = false) {
  setView('tournament');
  editingSaved = editSaved;
  const { tournament } = state;
  const current = tournament.rounds[tournament.rounds.length - 1];
  const finished = tournament.status === 'finished',
    complete = current.matches.every((match) => match.result);
  const reviewing = complete && !editingSaved;

  app.innerHTML = tournamentMarkup(state, { current, finished, reviewing, editing: editingSaved, readOnly });
  bindTournamentEvents(finished, complete);
  if (finished) activateTab('rank');
}
function activateTab(name) {
  document
    .querySelectorAll('.tab')
    .forEach((tab) => tab.classList.toggle('active', tab.dataset.tab === name));
  document
    .querySelectorAll('.panel')
    .forEach((panel) => panel.classList.toggle('active', panel.id === `panel-${name}`));
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
function bindTournamentEvents(finished, complete) {
  document
    .querySelectorAll('.tab')
    .forEach((tab) => tab.addEventListener('click', () => activateTab(tab.dataset.tab)));

  if (finished || readOnly) return;
  if (complete && !editingSaved) {
    document.querySelector('#editResults').addEventListener('click', () => renderTournament(true));
    document.querySelector('#nextRound').addEventListener('click', nextRound);
    return;
  }
  for (const row of document.querySelectorAll('.match')) {
    const input = row.querySelector('[data-delta]');
    const stepper = row.querySelector('.stepper');
    row.querySelector('.choices').addEventListener('change', (event) => {
      const draw = event.target.value === 'draw';
      stepper.disabled = draw;
      input.min = draw ? 0 : 1;
      if (draw) input.value = 0;
      else if (+input.value < 1) input.value = 1;
      markDirty();
    });
    stepper.addEventListener('click', (event) => {
      const step = event.target.dataset.step;
      if (!step) return;
      if (+step > 0) input.stepUp();
      else input.stepDown();
      markDirty();
    });
    input.addEventListener('input', markDirty);
  }
  document.querySelector('#cancelEdit')?.addEventListener('click', () => {
    renderTournament();
    showToast('已恢复到上次保存');
  });
  document.querySelector('#saveResults').addEventListener('click', saveResults);
}

function markDirty() {
  dirty = true;
  const total = document.querySelectorAll('.match').length;
  const done = document.querySelectorAll('.choices input:checked').length;
  document.querySelector('#roundStatus').textContent = `已选 ${done} / ${total} 桌`;
  document.querySelector('progress').value = done;
  document.querySelector('#actionsNote').textContent =
    done === total ? '请核对并保存成绩' : `还需录入 ${total - done} 桌`;
}

async function saveResults() {
  const results = [];
  for (const row of document.querySelectorAll('.match')) {
    const result = row.querySelector(':checked');
    if (!result) {
      row.querySelector('input').focus();
      return showToast(`请选择第 ${row.dataset.table} 桌的结果`, true);
    }
    const input = row.querySelector('[data-delta]');
    if (!input.reportValidity()) return;
    results.push({ table: Number(row.dataset.table), result: result.value, delta: Number(input.value) });
  }

  const button = document.querySelector('#saveResults');
  button.disabled = true;
  const wasEditing = editingSaved;
  try {
    state = await api('/api/round/results', {
      method: 'POST',
      body: JSON.stringify({ tournament_id: currentId, results }),
    });
    renderTournament();
    showToast(wasEditing ? '修改已保存' : '本轮成绩已保存');
  } catch (error) {
    showToast(error.message, true);
    button.disabled = false;
  }
}
async function nextRound() {
  if (dirty) return showToast('请先保存修改后的成绩', true);
  const button = document.querySelector('#nextRound');
  button.disabled = true;
  try {
    state = await api('/api/round/next', {
      method: 'POST',
      body: JSON.stringify({ tournament_id: currentId }),
    });
    renderTournament();
    showToast(state.tournament.status === 'finished' ? '比赛已完成' : '下一轮编排已生成');
  } catch (error) {
    showToast(error.message, true);
    button.disabled = false;
  }
}
function askDelete(id) {
  deleteId = id;
  deleteModal.hidden = false;
  confirmDelete.focus();
}

function canLeave() {
  return !dirty || confirm('本轮成绩尚未保存，确定放弃修改吗？');
}
window.addEventListener('beforeunload', (event) => {
  if (!dirty) return;
  event.preventDefault();
  event.returnValue = true;
});
async function returnToList() {
  if (view === 'login' || !canLeave()) return;
  try {
    await loadTournaments();
    renderDashboard();
  } catch (error) {
    showToast(error.message, true);
  }
}
homeButton.addEventListener('click', returnToList);
document.querySelector('.brand').addEventListener('click', (event) => {
  event.preventDefault();
  returnToList();
});
exportButton.addEventListener('click', () => {
  location.href = `/api/export?id=${currentId}`;
});
logoutButton.addEventListener('click', async () => {
  if (!canLeave()) return;
  try {
    await api('/api/logout', { method: 'POST', body: '{}' });
    if (!offline) history.replaceState(null, '', location.pathname);
    renderLogin();
  } catch (error) {
    showToast(error.message, true);
  }
});
cancelDelete.addEventListener('click', () => {
  deleteModal.hidden = true;
});
deleteModal.addEventListener('click', (event) => {
  if (event.target === deleteModal) cancelDelete.click();
});
confirmDelete.addEventListener('click', async () => {
  confirmDelete.disabled = true;
  try {
    await api(`/api/tournaments/${deleteId}`, { method: 'DELETE' });
    deleteModal.hidden = true;
    await loadTournaments();
    renderDashboard();
    showToast('赛事已删除');
  } catch (error) {
    showToast(error.message, true);
  } finally {
    confirmDelete.disabled = false;
  }
});
load();
