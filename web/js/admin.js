const $ = (s) => document.querySelector(s),
  h = (s) =>
    String(s).replace(
      /[&<>"']/g,
      (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
    );
const date = (t) => (t === null ? '永久有效' : new Date(t * 1000).toLocaleString('zh-CN', { hour12: false }));
let pending = null,
  issuedId = null,
  pendingAction = 'revoke';
function message(text, error = false) {
  $('#message').textContent = text;
  $('#message').className = error ? 'error' : '';
  $('#message').hidden = false;
}
function loginView() {
  $('#login').hidden = false;
  $('#panel').hidden = true;
  $('#logout').hidden = true;
  $('#result').hidden = true;
  $('#invitation').value = '';
  $('#code').textContent = '';
}
async function api(path, body) {
  const r = await fetch(
    path,
    body === undefined
      ? {}
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
  );
  const data = await r.json();
  if (!r.ok) {
    if (r.status === 401) loginView();
    throw Error(data.error || '操作失败，请重试');
  }
  return data;
}
async function action(button, fn) {
  button.disabled = true;
  try {
    await fn();
  } catch (e) {
    message(e.message, true);
  } finally {
    button.disabled = false;
  }
}
async function refresh() {
  const d = await api('/api/admin/credentials');
  $('#records').innerHTML = d.credentials.length
    ? d.credentials
        .map((c) => {
          const valid = !c.revoked && (c.expires === null || c.expires > Date.now() / 1000);
          return `<article class="record row"><div><h3>${h(c.name || '未填写称呼')} <span class="badge ${valid ? '' : 'inactive'}">${c.revoked ? '已作废' : valid ? '使用中' : '已到期'}</span></h3><p>${c.read_only ? '只读' : '可管理'} · 有效期：${date(c.expires)}</p><p class="muted">开通：${date(c.created)}</p></div><div class="record-actions">${valid ? `<button class="danger" data-action="revoke" data-id="${c.id}" data-name="${h(c.name || '未填写称呼')}">立即作废</button>` : ''}<button class="danger" data-action="delete" data-id="${c.id}" data-name="${h(c.name || '未填写称呼')}">删除记录</button></div></article>`;
        })
        .join('')
    : '<p>还没有发出凭证。在上方选择时长，即可开通。</p>';
  return d;
}
async function openPanel() {
  await refresh();
  $('#login').hidden = true;
  $('#panel').hidden = false;
  $('#logout').hidden = false;
}
$('#loginForm').onsubmit = (e) => {
  e.preventDefault();
  action(e.submitter, async () => {
    const f = e.target;
    await api('/api/login', { username: f.elements.username.value, password: f.elements.password.value });
    f.elements.password.value = '';
    await openPanel();
    $('#message').hidden = true;
  });
};
$('#createForm').onsubmit = (e) => {
  e.preventDefault();
  action(e.submitter, async () => {
    const f = e.target,
      d = await api('/api/admin/credentials', {
        name: f.elements.name.value,
        read_only: f.elements.permission.value === 'read',
        hours: f.elements.hours.value === 'permanent' ? null : Number(f.elements.hours.value),
      });
    issuedId = d.credential.id;
    $('#result').hidden = false;
    $('#resultWho').textContent =
      `${d.credential.name ? `送给 ${d.credential.name} · ` : ''}${d.credential.read_only ? '只读' : '可管理'} · 有效期：${date(d.credential.expires)}`;
    $('#code').textContent = d.code;
    $('#invitation').value =
      `${d.credential.name ? d.credential.name + '，' : ''}您好！诚邀您使用掼序赛事工具。\n使用入口：${location.origin}/\n使用凭证：${d.code}\n${d.credential.read_only ? '只读' : '可管理'} · 有效期：${date(d.credential.expires)}\n打开网页，输入凭证即可进入。祝您比赛顺利！`;
    $('#result').scrollIntoView({ behavior: 'smooth', block: 'center' });
    message('开通成功！请复制下方邀请，发给使用者。');
    await refresh();
  });
};
$('#copy').onclick = () =>
  action($('#copy'), async () => {
    try {
      await navigator.clipboard.writeText($('#invitation').value);
      message('邀请已复制，可以粘贴到微信发送。');
    } catch {
      const t = $('#invitation');
      t.focus();
      t.select();
      message('请长按或按 Ctrl+C，复制已选中的邀请内容。');
    }
  });
$('#records').onclick = (e) => {
  const b = e.target.closest('[data-id]');
  if (!b) return;
  pending = b.dataset.id;
  pendingAction = b.dataset.action;
  const deleting = pendingAction === 'delete';
  $('#confirmTitle').textContent = deleting ? '确定删除这条记录？' : '确定作废这份凭证？';
  $('#confirmDescription').textContent = deleting
    ? '删除后，记录无法恢复，凭证立即失效。已经登录的使用者也无法继续操作。'
    : '作废后，对方立即失去使用权限，无法恢复。需要时可重新开通。';
  $('#revoke').textContent = deleting ? '确认删除' : '确认作废';
  $('#revokeName').textContent = `使用者：${b.dataset.name}`;
  $('#confirm').showModal();
};
$('#cancel').onclick = () => $('#confirm').close();
$('#revoke').onclick = () =>
  action($('#revoke'), async () => {
    await api('/api/admin/' + pendingAction, { id: pending });
    if (pending === issuedId) {
      $('#result').hidden = true;
      $('#invitation').value = '';
      $('#code').textContent = '';
    }
    $('#confirm').close();
    await refresh();
    message(pendingAction === 'delete' ? '记录已删除，凭证已失效。' : '凭证已作废，对方无法继续使用。');
  });
$('#refresh').onclick = () => action($('#refresh'), refresh);
$('#logout').onclick = () =>
  action($('#logout'), async () => {
    await api('/api/admin/logout', {});
    loginView();
    message('已退出管理。');
  });
(async () => {
  try {
    if ((await api('/api/admin/session')).authenticated) await openPanel();
  } catch (e) {
    message(e.message, true);
  }
})();
