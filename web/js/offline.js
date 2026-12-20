/* APK/file 模式下，用 localStorage 接管原有 /api 接口。HTTP 模式继续使用 Python 后端。 */
(() => {
  if (location.protocol !== 'file:') return;

  const KEY = 'guandan-swiss-store-v2';
  class AppError extends Error {
    constructor(message, status = 400) {
      super(message);
      this.status = status;
    }
  }
  function load() {
    const data = localStorage.getItem(KEY);
    if (data) return JSON.parse(data);
    const legacy = JSON.parse(localStorage.getItem('guandan-swiss-state-v1') || 'null');
    if (!legacy?.tournament) return { next_id: 1, tournaments: {} };
    Object.assign(legacy.tournament, { id: 1, updated_at: new Date().toISOString() });
    const store = { next_id: 2, tournaments: { 1: legacy } };
    save(store);
    return store;
  }
  function summaries(store) {
    return Object.values(store.tournaments)
      .map(({ tournament: t }) => ({
        id: t.id,
        name: t.name,
        status: t.status,
        teams: t.teams.length,
        round: t.rounds.length,
        rounds_total: t.rounds_total,
        updated_at: t.updated_at,
      }))
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  }
  const save = (state) => localStorage.setItem(KEY, JSON.stringify(state));
  const pairKey = (a, b) => [a, b].sort((x, y) => x - y).join(':');

  function scoreMatch(result, delta) {
    if (result === 'draw') {
      if (delta !== 0) throw new AppError('平局的级差必须为 0');
      return [
        [1, 13, 0],
        [1, 13, 0],
      ];
    }
    if (!['home', 'away'].includes(result) || !Number.isInteger(delta) || delta < 1 || delta > 13)
      throw new AppError('胜负局的级差须为 1～13');
    const winner = [2, Math.min(13 + delta, 26), delta],
      loser = [0, Math.max(13 - delta, 0), -delta];
    return result === 'home' ? [winner, loser] : [loser, winner];
  }

  function standings(state) {
    const stats = Object.fromEntries(
      state.tournament.teams.map((team) => [
        team.id,
        {
          ...team,
          match_points: 0,
          level_points: 0,
          level_diff: 0,
          wins: 0,
          draws: 0,
          losses: 0,
          byes: 0,
          opponents: [],
        },
      ]),
    );
    const direct = {};
    state.tournament.rounds.forEach((round) => {
      if (round.bye !== null)
        Object.assign(stats[round.bye], {
          match_points: stats[round.bye].match_points + 1.5,
          level_points: stats[round.bye].level_points + 17,
          level_diff: stats[round.bye].level_diff + 17,
          byes: stats[round.bye].byes + 1,
        });
      round.matches.forEach((match) => {
        if (match.result === null) return;
        const home = stats[match.home],
          away = stats[match.away];
        const [homeScore, awayScore] = scoreMatch(match.result, match.delta);
        [
          [home, homeScore],
          [away, awayScore],
        ].forEach(([stat, score]) => {
          stat.match_points += score[0];
          stat.level_points += score[1];
          stat.level_diff += score[2];
        });
        home.opponents.push(away.id);
        away.opponents.push(home.id);
        if (match.result === 'draw') {
          home.draws++;
          away.draws++;
          direct[pairKey(home.id, away.id)] = 'draw';
        } else {
          const winner = match.result === 'home' ? home : away,
            loser = match.result === 'home' ? away : home;
          winner.wins++;
          loser.losses++;
          direct[pairKey(home.id, away.id)] = String(winner.id);
        }
      });
    });
    Object.values(stats).forEach(
      (stat) => (stat.opponent_points = stat.opponents.reduce((sum, id) => sum + stats[id].match_points, 0)),
    );
    const groups = new Map();
    Object.values(stats).forEach((stat) =>
      groups.set(stat.match_points, [...(groups.get(stat.match_points) || []), stat]),
    );
    const ordered = [];
    [...groups.keys()]
      .sort((a, b) => b - a)
      .forEach((matchPoints) => {
        const group = groups.get(matchPoints),
          two = group.length === 2;
        group.sort((a, b) => {
          let headA = 0,
            headB = 0;
          if (two) {
            const winner = direct[pairKey(a.id, b.id)];
            headA = winner === String(a.id) ? 1 : winner && winner !== 'draw' ? -1 : 0;
            headB = -headA;
          }
          const keysA = [a.level_points, headA, a.wins, a.draws, a.level_diff, a.opponent_points];
          const keysB = [b.level_points, headB, b.wins, b.draws, b.level_diff, b.opponent_points];
          for (let i = 0; i < keysA.length; i++) if (keysA[i] !== keysB[i]) return keysB[i] - keysA[i];
          return a.previous_rank - b.previous_rank || a.seed - b.seed;
        });
        ordered.push(...group);
      });
    ordered.forEach((stat, index) => (stat.rank = index + 1));
    return ordered;
  }

  function opponentMap(state) {
    const opponents = Object.fromEntries(state.tournament.teams.map((team) => [team.id, new Set()]));
    state.tournament.rounds.forEach((round) =>
      round.matches.forEach((match) => {
        opponents[match.home].add(match.away);
        opponents[match.away].add(match.home);
      }),
    );
    return opponents;
  }

  function findPairs(ids, scores, ranks, opponents) {
    const memo = new Map();
    function solve(remaining) {
      if (!remaining.length) return [];
      const memoKey = remaining.join(',');
      if (memo.has(memoKey)) return memo.get(memoKey);
      const first = remaining[0];
      const candidates = remaining
        .slice(1)
        .filter((team) => !opponents[first].has(team))
        .sort(
          (a, b) =>
            Math.abs(scores[first] - scores[a]) - Math.abs(scores[first] - scores[b]) ||
            Math.abs(ranks[first] - ranks[a]) - Math.abs(ranks[first] - ranks[b]) ||
            ranks[a] - ranks[b],
        );
      for (const second of candidates) {
        const tail = solve(remaining.slice(1).filter((team) => team !== second));
        if (tail !== null) {
          const result = [[first, second], ...tail];
          memo.set(memoKey, result);
          return result;
        }
      }
      memo.set(memoKey, null);
      return null;
    }
    return solve(ids);
  }

  function makeRound(state) {
    const tournament = state.tournament,
      number = tournament.rounds.length + 1,
      current = standings(state);
    let ids = current.map((item) => item.id);
    const scores = Object.fromEntries(current.map((item) => [item.id, item.match_points]));
    const ranks = Object.fromEntries(current.map((item) => [item.id, item.rank]));
    const opponents = opponentMap(state);
    let bye = null,
      pairs = null;
    if (number === 1 && tournament.first_pairing === 'random') ids.sort(() => Math.random() - 0.5);
    if (ids.length % 2) {
      const byeCounts = Object.fromEntries(current.map((item) => [item.id, item.byes]));
      for (const candidate of [...ids].reverse().filter((id) => byeCounts[id] === 0)) {
        const remaining = ids.filter((id) => id !== candidate);
        const candidatePairs =
          number === 1 && tournament.first_pairing === 'adjacent'
            ? remaining
                .filter((_, index) => index % 2 === 0)
                .map((id, index) => [id, remaining[index * 2 + 1]])
            : findPairs(remaining, scores, ranks, opponents);
        if (candidatePairs !== null) {
          bye = candidate;
          pairs = candidatePairs;
          break;
        }
      }
    } else if (number === 1 && tournament.first_pairing === 'adjacent') {
      pairs = ids.filter((_, index) => index % 2 === 0).map((id, index) => [id, ids[index * 2 + 1]]);
    } else pairs = findPairs(ids, scores, ranks, opponents);
    if (pairs === null) throw new AppError('在不重复交手的条件下无法完成本轮编排，请减少总轮数', 409);
    return {
      number,
      bye,
      matches: pairs.map(([one, two], index) => {
        const [home, away] =
          number % 2 ? [Math.min(one, two), Math.max(one, two)] : [Math.max(one, two), Math.min(one, two)];
        return { table: index + 1, home, away, result: null, delta: null };
      }),
    };
  }

  function createTournament(payload) {
    const name = String(payload.name || '').trim(),
      rawTeams = payload.teams,
      roundsTotal = payload.rounds_total;
    const firstPairing = payload.first_pairing || 'adjacent';
    if (!name || name.length > 60) throw new AppError('比赛名称须为 1～60 个字符');
    if (!Array.isArray(rawTeams) || rawTeams.length < 2 || rawTeams.length > 128)
      throw new AppError('参赛队数量须为 2～128 支');
    const maxRounds = rawTeams.length % 2 ? rawTeams.length : rawTeams.length - 1;
    if (!Number.isInteger(roundsTotal) || roundsTotal < 1 || roundsTotal > Math.min(15, maxRounds))
      throw new AppError(`为保证不重复交手，本次比赛最多可设 ${Math.min(15, maxRounds)} 轮`);
    if (!['adjacent', 'random'].includes(firstPairing)) throw new AppError('首轮编排方式无效');
    const names = new Set();
    const teams = rawTeams.map((raw, index) => {
      const teamName = String(raw.name || '').trim(),
        players = String(raw.players || '').trim();
      if (!teamName || teamName.length > 30)
        throw new AppError(`第 ${index + 1} 支队伍名称须为 1～30 个字符`);
      if (names.has(teamName)) throw new AppError(`队名“${teamName}”重复`);
      if (players.length > 60) throw new AppError(`“${teamName}”的队员信息过长`);
      names.add(teamName);
      return { id: index + 1, name: teamName, players, seed: index + 1, previous_rank: index + 1 };
    });
    const state = {
      tournament: {
        name,
        rounds_total: roundsTotal,
        first_pairing: firstPairing,
        status: 'running',
        teams,
        rounds: [],
      },
    };
    state.tournament.rounds.push(makeRound(state));
    return state;
  }

  const publicState = (state) =>
    state
      ? { tournament: state.tournament, standings: standings(state) }
      : { tournament: null, standings: [] };
  const reply = (body, status = 200) =>
    Promise.resolve(
      new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
    );

  window.fetch = async (url, options = {}) => {
    const { pathname: path, searchParams } = new URL(url, location.href),
      method = (options.method || 'GET').toUpperCase();
    if (!path.startsWith('/api/')) throw new AppError('离线模式不允许网络访问');
    try {
      if (path === '/api/session') return reply({ authenticated: true });
      const store = load();
      const payload = options.body ? JSON.parse(options.body) : {};
      if (path === '/api/tournaments' && method === 'GET') return reply({ tournaments: summaries(store) });
      const deleting = method === 'DELETE' && path.match(/^\/api\/tournaments\/(\d+)$/);
      let id = Number(deleting ? deleting[1] : (searchParams.get('id') ?? payload.tournament_id));
      let state = store.tournaments[id];
      if (path === '/api/tournaments' && method === 'POST') {
        state = createTournament(payload);
        id = store.next_id++;
        state.tournament.id = id;
        store.tournaments[id] = state;
      } else if (!state) throw new AppError('赛事不存在', 404);
      else if (path === '/api/state' && method === 'GET') return reply(publicState(state));
      else if (deleting) {
        delete store.tournaments[id];
        save(store);
        return reply({ tournaments: summaries(store) });
      } else if (path === '/api/round/results' && method === 'POST') {
        if (!state || state.tournament.status !== 'running') throw new AppError('当前没有进行中的比赛', 409);
        const round = state.tournament.rounds[state.tournament.rounds.length - 1],
          submitted = payload.results;
        if (!Array.isArray(submitted) || submitted.length !== round.matches.length)
          throw new AppError('请完整提交本轮全部牌桌成绩');
        const byTable = new Map(submitted.map((item) => [item.table, item]));
        if (byTable.size !== round.matches.length || round.matches.some((match) => !byTable.has(match.table)))
          throw new AppError('牌桌成绩缺失或重复');
        round.matches.forEach((match) => {
          const item = byTable.get(match.table);
          scoreMatch(item.result, item.delta);
          match.result = item.result;
          match.delta = item.delta;
        });
      } else if (path === '/api/round/next' && method === 'POST') {
        if (!state || state.tournament.status !== 'running') throw new AppError('当前没有进行中的比赛', 409);
        const tournament = state.tournament,
          round = tournament.rounds[tournament.rounds.length - 1];
        if (round.matches.some((match) => match.result === null))
          throw new AppError('请先保存本轮全部成绩', 409);
        if (round.number >= tournament.rounds_total) tournament.status = 'finished';
        else {
          standings(state).forEach(
            (item) => (tournament.teams.find((team) => team.id === item.id).previous_rank = item.rank),
          );
          tournament.rounds.push(makeRound(state));
        }
      } else throw new AppError('接口不存在', 404);
      state.tournament.updated_at = new Date().toISOString();
      save(store);
      return reply({ ...publicState(state), id });
    } catch (error) {
      return reply({ error: error.message || '处理失败' }, error.status || 400);
    }
  };
})();
