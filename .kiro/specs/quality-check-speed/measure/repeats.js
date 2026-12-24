// 検査(試験の全件、画面のビルド、品質の確かめ、Lean の検査)ごとに、役ごとの回数と、
// 「同じ中身への繰り返し」の回数と時間を数える。
// 使い方: node repeats.js <extract の出力のフォルダ> [この時刻より後(ISO)] [仕事の名前(1 つだけ見るとき)]
// 「同じ中身への繰り返し」= 同じ仕事の中で、同じ種類の検査の前の回の始まりから、この回の始まりまでに、
//   ファイルを書く道具(Edit・Write・NotebookEdit)の呼び出しも、コミットを作る・取り込むコマンドも、
//   どの会話にも 1 つも無い。Bash でファイルを書き換えた分(sed -i など)は見ていないので、多めに出る。
// 「役をまたぐ繰り返し」= 同じ中身への繰り返しのうち、前の回を走らせた会話と、この回を走らせた会話が違う物。
// 役: 会話の役の名前(実装者・最終検証者・スペック管理者など)。役の無い会話は main、サブエージェントは sub。
const fs = require('fs');
const path = require('path');
const PREFIX = '-workspace--worktrees-agent-web-developer-';
const [dir, since, only] = process.argv.slice(2);
const from = since ? Date.parse(since) : 0;
const SELF = new Set(['quality-gate', 'mutation-by-function', 'mutation-by-function-2', 'mutation-scope-review', 'test-speed-quality', 'test-rework', 'frontend-test-rework', 'quality-settings-screen', 'test-time-gate', 'stalled-review-wait', 'rsn-cleanup', 'keep-existing-behavior', 'flaky-tests', 'test-standard', 'quality-check-speed']);

function kindOf(c) {
  const cmd = c.command || '';
  if (/kiro-quality\s+check/.test(cmd)) return /--phase\s+final/.test(cmd) ? 'gate-final' : 'gate-task';
  if (/mutmut|stryker/.test(cmd)) return null;
  if (/lean\/check/.test(cmd)) return 'lean-check';
  if (/\bnpm run build\b|\bvite build\b|\btsc\b/.test(cmd)) return 'fe-build';
  if (/\bpytest\b/.test(cmd) && !/--cov/.test(cmd)) return 'be-tests';
  if (/\bvitest\b|\bnpm (run )?test\b/.test(cmd) && !/--coverage/.test(cmd)) return 'fe-tests';
  return null;
}
// 全件とみなす下限(秒)。これより短い物は、一部だけを走らせた物として数えない。
const MIN = { 'be-tests': 120, 'fe-tests': 40, 'fe-build': 5, 'gate-final': 30, 'gate-task': 5, 'lean-check': 5 };

const total = {};
for (const f of fs.readdirSync(dir)) {
  if (!f.startsWith(PREFIX)) continue;
  const job = f.slice(PREFIX.length).replace(/\.json$/, '');
  if (only ? job !== only : SELF.has(job)) continue;
  const sessions = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const writes = [];
  const runs = [];
  for (const s of sessions) {
    const role = s.parent ? 'sub' : (s.role || 'main').replace('kiro:', '');
    for (const c of s.calls) {
      if (/^(Edit|Write|NotebookEdit)$/.test(c.name)) writes.push(c.start);
      if (c.name !== 'Bash' || !c.command) continue;
      if (/git (commit|merge|pull|rebase|cherry-pick|reset|checkout|switch|apply|stash)\b/.test(c.command)) writes.push(c.start);
      const kind = kindOf(c);
      if (!kind) continue;
      const end = c.bg ? c.done || null : c.end;
      if (end === null) continue;
      const sec = (end - c.start) / 1000;
      if (sec < MIN[kind]) continue;
      runs.push({ kind, role, session: s.session, start: c.start, sec });
    }
  }
  runs.sort((a, b) => a.start - b.start);
  const prev = {};
  for (const r of runs) {
    const p = prev[r.kind];
    r.same = p !== undefined && !writes.some((t) => t > p.start && t < r.start);
    r.cross = r.same && p.session !== r.session;
    prev[r.kind] = r;
    if (r.start < from) continue;
    const k = (total[r.kind] = total[r.kind] || { n: 0, min: 0, same: 0, sameMin: 0, cross: 0, crossMin: 0, roles: {} });
    k.n++; k.min += r.sec / 60;
    if (r.same) { k.same++; k.sameMin += r.sec / 60; }
    if (r.cross) { k.cross++; k.crossMin += r.sec / 60; }
    const ro = (k.roles[r.role] = k.roles[r.role] || { n: 0, same: 0 });
    ro.n++; if (r.same) ro.same++;
  }
}
for (const [kind, k] of Object.entries(total)) {
  const roles = Object.entries(k.roles).map(([r, v]) => `${r} ${v.n}(同じ中身 ${v.same})`).join('、');
  console.log(`${kind.padEnd(11)} ${String(k.n).padStart(4)} 回 ${k.min.toFixed(0).padStart(5)} 分 | 同じ中身への繰り返し ${String(k.same).padStart(3)} 回 ${k.sameMin.toFixed(0).padStart(4)} 分(うち、役をまたぐ物 ${k.cross} 回 ${k.crossMin.toFixed(0)} 分)| ${roles}`);
}
