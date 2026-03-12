const sb = supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY);
let prevRanks = {};

function fmt(iso) {
  if (!iso) return '—';
  return iso.substring(0, 16).replace('T', ' ');
}

function rankIcon(r) {
  if (r === 1) return '🏆';
  if (r === 2) return '🥈';
  if (r === 3) return '🥉';
  return r;
}

function rankCls(r) {
  if (r === 1) return 'r1';
  if (r === 2) return 'r2';
  if (r === 3) return 'r3';
  return '';
}

function rankNumCls(r) {
  if (r === 1) return 'g';
  if (r <= 3)  return 's';
  return '';
}

async function refresh() {
  const { data, error } = await sb
    .from('teams')
    .select('*')
    .order('total_points', { ascending: false });

  if (error || !data) return;

  const newRanks = {};
  data.forEach((t, i) => newRanks[t.id] = i + 1);

  // ── Desktop table ──────────────────────────────
  const tbody = document.getElementById('teams-body');
  if (tbody) {
    tbody.innerHTML = '';
    data.forEach((team, i) => {
      const rank = i + 1;
      const prev = prevRanks[team.id];
      const moved = prev && prev !== rank;
      let arrow = '';
      if (moved) arrow = prev > rank
        ? `<span style="color:var(--green);font-size:.7rem;margin-left:4px;">▲</span>`
        : `<span style="color:var(--crimson);font-size:.7rem;margin-left:4px;">▼</span>`;

      const tr = document.createElement('tr');
      tr.className = rankCls(rank);
      tr.style.cursor = 'pointer';
      tr.onclick = () => window.location = `/team/${team.id}`;

      if (moved) {
        tr.style.background = 'rgba(230,57,70,0.10)';
        setTimeout(() => { tr.style.transition = 'background 1s'; tr.style.background = ''; }, 50);
      }

      tr.innerHTML = `
        <td>
          <div class="rank-no ${rankNumCls(rank)}">${rankIcon(rank)}${arrow}</div>
        </td>
        <td>
          <div class="team-name">${team.team_name}</div>
          <div class="team-lead">CDR ${team.team_leader.toUpperCase()}</div>
        </td>
        <td>
          <span class="score-chip ${rank === 1 ? 'gold' : ''}">${team.total_points}</span>
        </td>
        <td class="ts">${fmt(team.last_updated)}</td>
        <td style="text-align:center;">
          <a href="/team/${team.id}" class="intel-btn" onclick="event.stopPropagation()">◈ VIEW</a>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  // ── Mobile cards ───────────────────────────────
  const cards = document.getElementById('teams-cards');
  if (cards) {
    cards.innerHTML = '';
    data.forEach((team, i) => {
      const rank = i + 1;
      const card = document.createElement('a');
      card.className = `lb-mobile-card ${rankCls(rank)}`;
      card.href = `/team/${team.id}`;
      card.innerHTML = `
        <div class="lbm-rank ${rankNumCls(rank)}">${rankIcon(rank)}</div>
        <div class="lbm-info">
          <div class="lbm-name">${team.team_name}</div>
          <div class="lbm-leader">CDR ${team.team_leader.toUpperCase()}</div>
        </div>
        <div class="lbm-score">
          <div class="lbm-pts ${rank === 1 ? 'gold' : ''}">${team.total_points}</div>
          <div class="lbm-view">◈ VIEW</div>
        </div>
      `;
      cards.appendChild(card);
    });
  }

  // ── Update stat cards ──────────────────────────
  if (data.length) {
    const topTeamEl = document.querySelectorAll('.s-val.amber')[0];
    const topPtsEl  = document.querySelectorAll('.s-val.amber')[1];
    const lastTsEl  = document.getElementById('last-ts');
    if (topTeamEl) topTeamEl.textContent = data[0].team_name;
    if (topPtsEl)  topPtsEl.textContent  = data[0].total_points;
    if (lastTsEl && data[0].last_updated)
      lastTsEl.textContent = data[0].last_updated.substring(11, 16);
  }

  prevRanks = newRanks;

  // ── Pulse live indicator ───────────────────────
  const dot = document.querySelector('.live-dot');
  const lbl = document.getElementById('live-lbl');
  if (dot) {
    dot.style.background = '#fff';
    dot.style.boxShadow  = '0 0 12px #fff';
    setTimeout(() => { dot.style.background = ''; dot.style.boxShadow = ''; }, 700);
  }
  if (lbl) { lbl.textContent = 'UPDATED'; setTimeout(() => lbl.textContent = 'LIVE', 1800); }
}

// Real-time subscription
sb.channel('lb-rt')
  .on('postgres_changes', { event: '*', schema: 'public', table: 'teams' }, refresh)
  .subscribe();

// 30s fallback poll
setInterval(refresh, 30000);