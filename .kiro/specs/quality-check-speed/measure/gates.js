// 最終検証の計測(kiro-quality check --phase final)の 1 回ごとの時間と、繰り返しの種類を出す。
// 使い方: node gates.js <extract の出力のフォルダ> [この時刻より後(ISO)]
// 「同じコミット」= 前の最終の計測の始まりから、この計測の始まりまでに、その仕事の記録に
// コミットを作る・取り込むコマンドが 1 つも無い。
const fs = require('fs');
const path = require('path');
const PREFIX = '-workspace--worktrees-agent-web-developer-';
const [dir, since] = process.argv.slice(2);
const from = since ? Date.parse(since) : 0;
const rows = [];
for (const f of fs.readdirSync(dir)) {
  if (!f.startsWith(PREFIX)) continue;
  const job = f.slice(PREFIX.length).replace(/\.json$/, '');
  const sessions = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const gates = [];
  const commits = [];
  const lostAt = [];
  for (const s of sessions) {
    for (const p of s.prompts || []) if (/background-tasks-lost/.test(p.head)) lostAt.push([s.session, p.ts]);
    for (const c of s.calls) {
      if (c.name !== 'Bash' || !c.command) continue;
      if (/git (commit|merge|pull|rebase|cherry-pick|reset|checkout|switch)\b/.test(c.command)) commits.push(c.start);
      if (!/kiro-quality\s+check/.test(c.command) || !/--phase\s+final/.test(c.command)) continue;
      const end = c.bg ? c.done || null : c.end;
      gates.push({ job, session: s.session, role: s.parent ? 'sub' : s.role || 'main', start: c.start, end, bg: !!c.bg, status: c.status, tail: (c.tail || '').replace(/\s+/g, ' ') });
    }
  }
  gates.sort((a, b) => a.start - b.start);
  let prev = null;
  for (const g of gates) {
    g.same = prev !== null && !commits.some((t) => t > prev.start && t < g.start);
    if (g.end === null) {
      const lost = lostAt.filter(([id, t]) => id === g.session && t > g.start).map(([, t]) => t).sort((a, b) => a - b)[0];
      g.lostAfter = lost ? (lost - g.start) / 60000 : null;
    }
    prev = g;
    if (g.start >= from) rows.push(g);
  }
}
rows.sort((a, b) => a.start - b.start);
const t = (x) => new Date(x).toISOString().slice(5, 16);
let n = 0, sum = 0, same = 0, sameSum = 0, lost = 0, lostSum = 0;
const durs = [];
for (const g of rows) {
  const d = g.end ? (g.end - g.start) / 60000 : null;
  if (d !== null && d < 0.5) continue; // 引数の誤りなどで、すぐ終わった起動
  n++;
  if (d !== null) { sum += d; durs.push(d); if (g.same) { same++; sameSum += d; } } else { lost++; lostSum += g.lostAfter || 0; }
  const res = /合格/.test(g.tail) && !/不合格/.test(g.tail) ? 'pass' : /不合格/.test(g.tail) ? 'fail' : g.status || '';
  console.log(t(g.start), g.job.padEnd(30), g.role.replace('kiro:', '').padEnd(12), (d === null ? 'lost' + (g.lostAfter ? '>' + g.lostAfter.toFixed(0) : '?') : d.toFixed(1)).padStart(8), g.bg ? 'BG' : 'fg', g.same ? 'same-commit' : '           ', res);
}
durs.sort((a, b) => a - b);
const q = (p) => (durs.length ? durs[Math.min(durs.length - 1, Math.floor(p * durs.length))].toFixed(1) : '-');
console.log(`runs=${n} finished=${durs.length} sum=${sum.toFixed(0)}m median=${q(0.5)} p25=${q(0.25)} p75=${q(0.75)} max=${q(1)} | same-commit=${same} (${sameSum.toFixed(0)}m) | lost=${lost} (>=${lostSum.toFixed(0)}m)`);
