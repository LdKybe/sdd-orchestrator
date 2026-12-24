// 最終検証の計測(kiro-quality check --phase final)どうしの間に、何が変わったかを数える。
// 使い方: node between.js <extract の出力のフォルダ> <リポジトリ> [この時刻より後(ISO)]
// 間のコミットは、件名に (<仕事の名前>) を持つ物を、コミットの時刻で選ぶ。
// 種類: same = コミットが無い、docs = 書類だけ、tests = テストと書類だけ、source = テスト以外のソースを含む。
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const PREFIX = '-workspace--worktrees-agent-web-developer-';
const [dir, repo, since] = process.argv.slice(2);
const from = since ? Date.parse(since) : 0;

const isDoc = (f) => /^\.kiro\//.test(f) || /\.md$/.test(f) || /^docs\//.test(f);
const isTest = (f) => /(^|\/)tests?\//.test(f) || /\.test\.tsx?$/.test(f) || /(^|\/)test_[^/]*\.py$/.test(f) || /(^|\/)conftest\.py$/.test(f) || /^app\/frontend\/e2e\//.test(f);
const targetOf = (f) => (/^app\/frontend\//.test(f) ? 'frontend' : /^app\/plugins\/kiro\/backend\//.test(f) ? 'kiro-spec' : /^app\/backend\//.test(f) ? 'backend' : /^app\/plugins\//.test(f) ? 'plugins' : 'other');

function commitsOf(job) {
  const out = execFileSync('git', ['-C', repo, 'log', '--all', '--no-merges', '--format=%x01%H %ct', '--name-only', `--grep=(${job})`], { encoding: 'utf8', maxBuffer: 1 << 28 });
  const seen = new Map();
  for (const block of out.split('\x01').slice(1)) {
    const lines = block.split('\n').filter(Boolean);
    const [hash, ct] = lines[0].split(' ');
    seen.set(hash, { t: Number(ct) * 1000, files: lines.slice(1) });
  }
  return [...seen.values()];
}

const rows = [];
for (const f of fs.readdirSync(dir)) {
  if (!f.startsWith(PREFIX)) continue;
  const job = f.slice(PREFIX.length).replace(/\.json$/, '');
  const sessions = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const gates = [];
  for (const s of sessions) for (const c of s.calls) {
    if (c.name !== 'Bash' || !c.command) continue;
    if (!/kiro-quality\s+check/.test(c.command) || !/--phase\s+final/.test(c.command)) continue;
    const end = c.bg ? c.done || null : c.end;
    if (end !== null && end - c.start < 30000) continue;
    gates.push({ job, start: c.start, end });
  }
  if (gates.length < 2) continue;
  gates.sort((a, b) => a.start - b.start);
  const commits = commitsOf(job);
  for (let i = 1; i < gates.length; i++) {
    const g = gates[i];
    if (g.start < from) continue;
    const files = new Set();
    for (const c of commits) if (c.t > gates[i - 1].start && c.t <= g.start) for (const x of c.files) files.add(x);
    const src = [...files].filter((x) => !isDoc(x) && !isTest(x));
    const tests = [...files].filter((x) => !isDoc(x) && isTest(x));
    const kind = files.size === 0 ? 'same' : src.length ? 'source' : tests.length ? 'tests' : 'docs';
    const targets = [...new Set([...src, ...tests].map(targetOf))].sort().join('+');
    rows.push({ job, kind, targets, min: g.end ? (g.end - g.start) / 60000 : null, start: g.start, nsrc: src.length, ntests: tests.length });
  }
}
rows.sort((a, b) => a.start - b.start);
const sum = {};
for (const r of rows) {
  console.log(new Date(r.start).toISOString().slice(5, 16), r.job.padEnd(32), r.kind.padEnd(7), (r.min === null ? 'lost' : r.min.toFixed(1)).padStart(6), `src=${r.nsrc} tests=${r.ntests}`, r.targets);
  const s = (sum[r.kind] = sum[r.kind] || { n: 0, min: 0 });
  s.n++; s.min += r.min || 0;
}
console.log(Object.entries(sum).map(([k, v]) => `${k}: ${v.n} 回 ${v.min.toFixed(0)} 分`).join(' | '), `| 計 ${rows.length} 回`);
