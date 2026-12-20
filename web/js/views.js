const h = (value) =>
  String(value ?? '').replace(
    /[&<>'"]/g,
    (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[char],
  );
const points = (value) => (Number.isInteger(value) ? value : Number(value).toFixed(1));
function resultText(match, teams) {
  if (!match.result) return '待录入';
  if (match.result === 'draw') return `平局 · 13:13`;
  const winner = teams[match.result === 'home' ? match.home : match.away];
  return `${h(winner.name)} 胜 · 级差 ${match.delta}`;
}
function rankTableMarkup(state) {
  return `<div class="section-head"><div><h2>${state.tournament.status === 'finished' ? '最终排名' : '实时排名'}</h2><p>最高场分 ${points(state.standings[0].match_points)} · 同分排序详见比赛规则</p></div></div>
  <div class="card table-card"><div class="table-wrap"><table class="rank-table"><thead><tr>
    <th>名次</th>
    <th>队伍</th>
    <th>场分</th>
    <th>级差分</th>
    <th>胜</th>
    <th>平</th>
    <th>负</th>
    <th>累计级差</th>
    <th>对手分</th>
    <th>轮空</th></tr></thead><tbody>${state.standings
      .map(
        (item) => `
  <tr>
    <td data-label="名次" class="rank-cell">${item.rank}</td>
    <td data-label="队伍" class="team-cell"><span><strong>${h(item.name)}</strong><small>${h(item.players)}</small></span></td>
    <td data-label="场分" class="points">${points(item.match_points)}</td>
    <td data-label="级差分">${item.level_points}</td>
    <td data-label="胜">${item.wins}</td>
    <td data-label="平">${item.draws}</td>
    <td data-label="负">${item.losses}</td>
    <td data-label="累计级差">${item.level_diff > 0 ? '+' : ''}${item.level_diff}</td>
    <td data-label="对手分">${points(item.opponent_points)}</td>
    <td data-label="轮空">${item.byes}</td>
  </tr>`,
      )
      .join('')}</tbody></table></div></div>`;
}
function pairingsTableMarkup(state, teams) {
  const played = state.tournament.rounds.reduce(
    (sum, round) => sum + round.matches.filter((match) => match.result).length,
    0,
  );
  const rows = state.tournament.rounds
    .flatMap((round) => [
      ...round.matches.map(
        (match) => `
  <tr>
    <td data-label="轮次" class="round-label">第 ${round.number} 轮</td>
    <td data-label="桌号">${match.table}</td>
    <td data-label="主队"><strong>${h(teams[match.home].name)}</strong></td>
    <td data-label="客队"><strong>${h(teams[match.away].name)}</strong></td>
    <td data-label="结果">${match.result ? resultText(match, teams) : '<span class="pending">待录入</span>'}</td>
  </tr>`,
      ),
      ...(round.bye
        ? [
            `
  <tr>
    <td data-label="轮次" class="round-label">第 ${round.number} 轮</td>
    <td data-label="桌号">—</td>
    <td data-label="队伍"><strong>${h(teams[round.bye].name)}</strong></td>
    <td data-label="状态" class="pending">轮空</td>
    <td data-label="结果">1.5 场分 · 17 级差分</td>
  </tr>`,
          ]
        : []),
    ])
    .join('');
  return `<div class="section-head"><div><h2>对阵汇总</h2><p>已录入 ${played} 桌成绩</p></div><span class="status-chip">已生成 ${state.tournament.rounds.length} 轮</span></div>
  <div class="card table-card"><div class="table-wrap"><table class="pairing-table"><thead><tr>
    <th>轮次</th>
    <th>桌号</th>
    <th>主队</th>
    <th>客队</th>
    <th>比赛结果</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}
function rulesMarkup() {
  return `<div class="section-head"><div><h2>比赛规则</h2><p>以创建比赛时锁定的参数和以下计分方式为准</p></div></div><div class="rules-grid">
    <article class="card rule-card"><span class="rule-icon">配</span><h3>积分编排</h3><p>首轮按相邻编号或随机抽签。第二轮起优先安排场分相同或相近的队伍交手，同一阶段不重复相遇。</p></article>
    <article class="card rule-card"><span class="rule-icon">分</span><h3>计分方式</h3><p>胜、平、负分别积 2、1、0 场分。级差分采用 26:0 制：平局 13:13，每 1 级差增减 1 分，封顶 26:0。</p></article>
    <article class="card rule-card"><span class="rule-icon">序</span><h3>同分排名</h3><ol><li>级差分</li><li>两队同分时直接交手</li><li>胜轮数、平轮数</li><li>累计级差、对手分</li><li>前一轮排名</li></ol></article>
    <article class="card rule-card"><span class="rule-icon">空</span><h3>单数轮空</h3><p>优先安排积分最低且从未轮空的队伍，每队最多一次。轮空计 1.5 场分、17 级差分。</p></article>
    <article class="card rule-card"><span class="rule-icon">轮</span><h3>规定轮数</h3><p>所有队伍持续参赛，规定轮数打满后按累计成绩排名，不因单轮失利淘汰。</p></article>
    <article class="card rule-card"><span class="rule-icon">注</span><h3>赛事规程优先</h3><p>正式赛事可另行规定场分换算、轮数、时间、牌副数和同分细则。本工具当前锁定为创建页所示的单阶段双人赛。</p></article>
  </div><p class="source-note">口径参考《竞技掼蛋竞赛规则（试行）》第 26、47、49 条；主办方补充规程与规则冲突时，应先确认当场裁判口径。</p>`;
}
function dashboardMarkup(tournaments, readOnly, offline) {
  const events = tournaments
    .map((item) => {
      const finished = item.status === 'finished';
      const updated = new Date(item.updated_at).toLocaleString('zh-CN', {
        month: 'numeric',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
      return `<article class="event">
      <div>
        <span class="status-chip ${finished ? 'finished' : ''}">${finished ? '已结束' : '进行中'}</span>
        <h2>${h(item.name)}</h2>
        <p>第 ${item.round} / ${item.rounds_total} 轮 · ${item.teams} 支队伍 · ${updated} 更新</p>
      </div>
      <div class="event-actions">
        <button class="secondary" data-open="${item.id}">${finished ? '查看成绩' : readOnly ? '查看赛事' : '继续比赛'}</button>
        ${readOnly ? '' : `<button class="remove" data-delete="${item.id}" aria-label="删除${h(item.name)}">删除</button>`}
      </div>
    </article>`;
    })
    .join('');
  return `<header class="dashboard-head">
    <h1>赛事列表${offline ? ' · 离线' : ''}</h1>
    ${readOnly ? '<span class="status-chip">只读</span>' : '<button class="primary" id="createTournament">＋ 新建比赛</button>'}
  </header>
  <section class="card">${events || `<div class="empty-state"><h2>暂无赛事</h2>${readOnly ? '' : '<p>选择「新建比赛」，录入队伍后即可生成首轮对阵。</p>'}</div>`}</section>`;
}

function matchMarkup(match, teams, locked) {
  const { table, result, delta } = match;
  function choice(value, team) {
    const content = team
      ? `<span class="team-id">${team.id}</span>
      <span class="team"><strong>${h(team.name)}</strong><small>${h(team.players)}</small></span>`
      : '平局';
    if (locked) return `<div class="choice ${result === value ? 'won' : ''}">${content}</div>`;
    const name = team ? h(team.name) + '胜' : '平局';
    return `<label class="choice">
      <input type="radio" name="result-${table}" value="${value}" aria-label="第 ${table} 桌${name}" ${result === value ? 'checked' : ''}>
      ${content}
    </label>`;
  }
  const fields = locked
    ? `<strong class="saved-result">${resultText(match, teams)}</strong>`
    : `
    <fieldset class="stepper" ${result === 'draw' ? 'disabled' : ''} aria-label="第 ${table} 桌级差">
      <button data-step="-1" aria-label="第 ${table} 桌减少级差">−</button>
      <input data-delta="${table}" aria-label="第 ${table} 桌级差" type="number" inputmode="numeric"
        min="${result === 'draw' ? 0 : 1}" max="13" value="${delta ?? 1}" required>
      <button data-step="1" aria-label="第 ${table} 桌增加级差">+</button>
    </fieldset>`;
  return `<article class="match" data-table="${table}">
    <span class="table-no"><b>${String(table).padStart(2, '0')}</b> 桌</span>
    <div class="choices" role="group" aria-label="第 ${table} 桌结果">
      ${choice('home', teams[match.home])}
      ${choice('draw')}
      ${choice('away', teams[match.away])}
    </div>
    ${fields}
  </article>`;
}

function roundActions(reviewing, editing, lastRound) {
  const note = reviewing ? '成绩已保存，请核对后继续' : '全部录入后保存，即可核对成绩';
  const buttons = reviewing
    ? `
    <button class="secondary" id="editResults">修改成绩</button>
    <button class="primary" id="nextRound">${lastRound ? '确认完成比赛' : '生成下一轮'}</button>`
    : `
    ${editing ? '<button class="secondary" id="cancelEdit">取消修改</button>' : ''}
    <button class="primary" id="saveResults">${editing ? '保存修改' : '保存本轮成绩'}</button>`;
  return `<div class="actions">
    <span id="actionsNote">${note}</span>
    <div class="actions-buttons">${buttons}</div>
  </div>`;
}

function tournamentMarkup(state, { current, finished, reviewing, editing, readOnly }) {
  const { tournament, standings } = state;
  const teams = Object.fromEntries(tournament.teams.map((team) => [team.id, team]));
  const total = current.matches.length;
  const done = current.matches.filter((match) => match.result).length;
  const status = readOnly
    ? '只读'
    : finished
      ? '已结束'
      : reviewing
        ? '已保存'
        : `已选 ${done} / ${total} 桌`;
  const ranking = finished ? '最终排名' : '实时排名';
  return `<header class="event-title">
    <div class="title-row"><h1>${h(tournament.name)}</h1>
    ${finished ? '' : '<span class="status-chip">进行中</span>'}</div>
    <p>${tournament.teams.length} 支队伍 · 共 ${tournament.rounds_total} 轮 · ${tournament.first_pairing === 'random' ? '首轮随机抽签' : '首轮相邻编号'}</p>
    ${finished ? `<div class="finish">比赛已结束 · 冠军 <strong>${h(standings[0].name)}</strong></div>` : ''}
  </header>
  <nav class="tabs" aria-label="赛事栏目">
    <button class="tab active" data-tab="round"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 4h13v5H3zM3 13h7v7H3zM14 17l6-6 2 2-6 6-3 1Z"/></svg>${finished ? '末轮成绩' : readOnly ? '本轮对阵' : '本轮录分'}</button>
    <button class="tab" data-tab="rank"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 4h8v5a4 4 0 0 1-8 0zM8 6H3q0 6 6 6m7-6h5q0 6-6 6m-3 1v6m-4 1h8"/></svg>${ranking}</button>
    <button class="tab" data-tab="pairings"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1"/></svg>对阵汇总</button>
    <button class="tab" data-tab="rules"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14"/></svg>比赛规则</button>
  </nav>
  <section class="panel active" id="panel-round">
    <div class="section-head">
      <h2>第 ${current.number} 轮对阵</h2>
      <div class="progress"><progress aria-label="已选牌桌" value="${done}" max="${total}"></progress><span id="roundStatus" role="status">${status}</span></div>
    </div>
    ${current.bye ? `<div class="bye">轮空 · ${h(teams[current.bye].name)}（1.5 场分、17 级差分）</div>` : ''}
    <div class="card match-list">
      <div class="column-head">
        <span>桌号</span>
        <span>${reviewing || readOnly ? '对阵' : '点选胜队或平局'}</span>
        <span>${reviewing || readOnly ? '本桌结果' : '级差'}</span>
      </div>
      ${current.matches.map((match) => matchMarkup(match, teams, finished || reviewing || readOnly)).join('')}
    </div>
    ${finished || readOnly ? '' : roundActions(reviewing, editing, current.number === tournament.rounds_total)}
  </section>
  <section class="panel" id="panel-rank">${rankTableMarkup(state)}</section>
  <section class="panel" id="panel-pairings">${pairingsTableMarkup(state, teams)}</section>
  <section class="panel" id="panel-rules">${rulesMarkup()}</section>`;
}
