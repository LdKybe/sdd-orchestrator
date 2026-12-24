// extract.js の出力から、仕事ごとの時間の内訳を出す。
// 使い方: node analyze.js <extract の出力のフォルダ> [仕事の名前…]   (名前を省くと全部)
// 時間は、区間の和集合で数える(並んで動いた分を二重に数えない)。単位は分。
const fs = require('fs');
const path = require('path');

const PREFIX = '-workspace--worktrees-agent-web-developer-';
const min = (ms) => Math.round(ms / 60000);

function union(list) {
  const s = list.filter(([a, b]) => b > a).sort((x, y) => x[0] - y[0]);
  const out = [];
  for (const [a, b] of s) {
    if (out.length && out[out.length - 1][1] >= a) out[out.length - 1][1] = Math.max(out[out.length - 1][1], b);
    else out.push([a, b]);
  }
  return out;
}
const total = (list) => list.reduce((n, [a, b]) => n + (b - a), 0);
function clip(list, from, to) {
  const out = [];
  for (const [a, b] of list) {
    const x = Math.max(a, from);
    const y = Math.min(b, to);
    if (y > x) out.push([x, y]);
  }
  return out;
}
function minus(list, cut) { // list から cut を引く(どちらも和集合)
  const out = [];
  for (let [a, b] of list) {
    for (const [c, d] of cut) {
      if (d <= a || c >= b) continue;
      if (c > a) out.push([a, c]);
      a = Math.max(a, d);
      if (a >= b) break;
    }
    if (a < b) out.push([a, b]);
  }
  return out;
}

// コマンドの種類
function kind(command, tail) {
  const c = command;
  const waits = /\bsleep\s+\d{2,}|\bsleep\s+[5-9]\b|until\s|while\s.*sleep|for i in \$\(seq/.test(c);
  const aboutQuality = /kiro-quality|kiro_spec\.quality|mutmut|stryker|mutant|survi|--cov|coverage/i;
  if (/kiro-quality\s+check/.test(c)) return /--phase\s+final/.test(c) ? 'gate-final' : /--phase\s+task/.test(c) ? 'gate-task' : 'gate-final';
  if (/(mutmut|stryker)\s+run|npx\s+stryker/.test(c)) return 'mutation';
  if (/--cov[= ]|--cov\b|--coverage\b|npm run coverage/.test(c)) return 'coverage';
  if (waits && (aboutQuality.test(c) || aboutQuality.test(tail || ''))) return 'wait-quality';
  if (/\bpytest\b|\bnpm (run )?test\b|\bvitest\b|unittest|node e2e\/|e2e\/.*\.cjs/.test(c)) return 'tests';
  if (/lean\/check|(^|[\s;&(])\.\/check\b|lake build|formulas (check|sync)/.test(c)) return 'lean';
  if (/npm run (build|lint)|ruff (check|format)|\btsc\b|oxlint/.test(c)) return 'lint-build';
  if (waits) return 'wait-other';
  return 'other';
}
const QUALITY = ['gate-final', 'gate-task', 'mutation', 'coverage', 'wait-quality'];
const WORK = [...QUALITY, 'tests', 'lean', 'lint-build'];

function phaseOf(skill) {
  if (!skill) return null;
  const s = skill.replace(/^\/?kiro[-:]/, '').trim().split(/\s/)[0];
  if (/^(discovery|spec-init|spec-requirements|spec-design|spec-tasks|spec-quick|validate-gap|validate-design|grilling|steering)/.test(s)) return 'spec';
  if (s === 'impl') return 'impl';
  if (s === 'validate-impl') return 'final';
  if (s === 'reflect') return 'reflect';
  return null;
}

function analyze(job, sessions) {
  const busy = []; // 仕事の全部の、動いていた区間
  const byKind = {}; // 種類 → 区間
  const review = []; // タスクの点検役のサブエージェントの区間
  const wording = []; // 日本語の読み直し役の区間
  const marks = []; // [時刻, 段階]
  const verdicts = [];
  const gates = [];
  let lost = 0;
  for (const s of sessions) {
    const own = s.active.map((x) => x.slice());
    for (const c of s.calls) {
      const end = c.bg ? c.done || null : c.end;
      if (c.name === 'Skill' && phaseOf(c.skill)) marks.push([c.start, phaseOf(c.skill)]);
      if (c.name === 'mcp__handoff__verdict' && c.args) verdicts.push({ ts: c.start, kind: 'DECISION', value: c.args.passed ? 'GO' : 'NO-GO', by: 'validator' });
      if (c.name !== 'Bash' || !c.command) continue;
      const k = kind(c.command, c.tail);
      if (k === 'gate-final') marks.push([c.start, 'final-gate']);
      if (/git commit/.test(c.command) && new RegExp('(feat|fix|test|refactor)\\(' + job + '\\)').test(c.command)) marks.push([c.start, 'impl']);
      if (c.bg && !c.done) { if (QUALITY.includes(k)) lost++; continue; }
      if (end === null) continue;
      // 裏で走らせたコマンドは、計測・テスト・ビルドの類だけを「動いていた」に数える(見張りの待ちは数えない)
      if (c.bg && WORK.includes(k)) own.push([c.start, end]);
      (byKind[k] = byKind[k] || []).push([c.start, end]);
      if (k.startsWith('gate')) gates.push({ start: c.start, min: (end - c.start) / 60000, phase: k, role: s.role, sub: !!s.parent, bg: !!c.bg, result: /合格|"passed": true/.test(c.tail || '') ? 'pass' : /不合格|"passed": false/.test(c.tail || '') ? 'fail' : '?' });
    }
    if (!s.parent) {
      for (const p of s.prompts) {
        const m = p.head.match(/<command-name>\/?(kiro[-:][\w-]+)/) || p.head.match(/^\/(kiro[-:][\w-]+)/);
        if (m && phaseOf(m[1])) marks.push([p.ts, phaseOf(m[1])]);
      }
      if (s.role === 'kiro:validator' && s.first) marks.push([s.first, 'final']);
      if (s.role === 'kiro:implementer' && s.first) marks.push([s.first, 'impl']);
      for (const v of s.verdicts) if (v.kind === 'DECISION') verdicts.push({ ...v, by: s.role || 'main' });
    } else {
      const d = s.description || '';
      if (/読み直し|wording/.test(d)) wording.push(...own);
      else if (/点検|レビュー|review|検証/i.test(d)) review.push(...own);
      for (const v of s.verdicts) verdicts.push({ ...v, by: 'sub', description: d });
    }
    busy.push(...own);
  }
  const all = union(busy);
  if (!all.length) return null;
  marks.sort((a, b) => a[0] - b[0]);
  const start = all[0][0];
  const end = all[all.length - 1][1];
  const implStart = (marks.find((m) => m[1] === 'impl') || [null])[0];
  // 最終検証の始まり: 最終検証のスキル(または最終検証者の会話)の始まり。記録に無ければ、最初の最終の計測
  const finalStart = (marks.find((m) => m[1] === 'final' && (!implStart || m[0] > implStart)) || marks.find((m) => m[1] === 'final-gate' && (!implStart || m[0] > implStart)) || [null])[0];
  const decisions = verdicts.filter((v) => v.kind === 'DECISION').sort((a, b) => a.ts - b.ts);
  const gos = decisions.filter((v) => v.value === 'GO');
  const goAt = gos.length ? gos[gos.length - 1].ts : null;
  const reflectStart = (marks.find((m) => m[1] === 'reflect') || [null])[0];
  const stop = goAt || reflectStart || end;
  const q = union(QUALITY.flatMap((k) => byKind[k] || []));
  const tests = minus(union(byKind.tests || []), q);
  const rev = union(review);
  const span = (from, to) => {
    if (from === null || to === null || to <= from) return null;
    const b = clip(all, from, to);
    return {
      wall: min(to - from), busy: min(total(b)),
      quality: min(total(clip(q, from, to))), tests: min(total(clip(tests, from, to))),
      review: min(total(clip(rev, from, to))),
      reviewNoQuality: min(total(minus(clip(rev, from, to), q))),
    };
  };
  const reviews = verdicts.filter((v) => v.kind === 'VERDICT');
  return {
    job, start, end, implStart, finalStart, goAt,
    spec: span(start, implStart || finalStart || end),
    impl: span(implStart, finalStart || stop),
    final: span(finalStart, stop),
    after: span(stop, end),
    whole: span(start, end),
    build: span(implStart, stop),
    kinds: Object.fromEntries(Object.entries(byKind).map(([k, v]) => [k, min(total(union(v)))])),
    gates,
    lost,
    decisions: decisions.map((v) => v.value),
    reviews: { approved: reviews.filter((v) => v.value === 'APPROVED').length, rejected: reviews.filter((v) => v.value === 'REJECTED').length },
  };
}

function main() {
  const [dir, ...names] = process.argv.slice(2);
  const out = [];
  for (const f of fs.readdirSync(dir)) {
    if (!f.startsWith(PREFIX)) continue;
    const job = f.slice(PREFIX.length).replace(/\.json$/, '');
    if (names.length && !names.includes(job)) continue;
    const r = analyze(job, JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')));
    if (r) out.push(r);
  }
  out.sort((a, b) => a.start - b.start);
  console.log(JSON.stringify(out));
}
main();
