// 会話の記録(~/.claude/projects/<フォルダ>/*.jsonl と subagents/*.jsonl)から、
// 道具の呼び出しごとの始まりと終わり、会話ごとの動いていた区間を取り出す。
// 使い方: node extract.js <出力のフォルダ> <記録のフォルダ>…
// 出力: <出力のフォルダ>/<記録のフォルダの名前>.json(会話ごとの並び)
const fs = require('fs');
const path = require('path');
const readline = require('readline');

const IDLE_CAP_MS = 15 * 60 * 1000; // 道具が動いていない間で、これより長い空きは「動いていない」と数える

function text(content) {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  return content.map((c) => (typeof c === 'string' ? c : c.text || (c.content ? text(c.content) : ''))).join('\n');
}

async function readSession(file, meta) {
  const calls = new Map();
  const notes = new Map(); // tool-use-id → 完了の知らせ(最初の時刻)
  const marks = []; // 動いていた区間を作るための目印 [時刻, 種類]
  const messages = []; // ほかのエージェントから届いた依頼・報告・合否
  const verdicts = []; // 返事の文にある合否の行(DECISION / VERDICT)
  const prompts = []; // 文で届いた入力の頭(スキルの呼び出しを含む)
  let role = meta.role || null;
  let first = null;
  let last = null;
  const rl = readline.createInterface({ input: fs.createReadStream(file), crlfDelay: Infinity });
  for await (const line of rl) {
    if (!line) continue;
    let d;
    try { d = JSON.parse(line); } catch { continue; }
    if (d.type === 'agent-setting' && !role) role = d.agentSetting;
    const ts = d.timestamp ? Date.parse(d.timestamp) : null;
    const note = (body) => {
      const re = /<task-notification>[\s\S]*?<\/task-notification>/g;
      for (const m of body.match(re) || []) {
        const id = (m.match(/<tool-use-id>(.*?)<\/tool-use-id>/) || [])[1];
        const status = (m.match(/<status>(.*?)<\/status>/) || [])[1];
        const summary = (m.match(/<summary>([\s\S]*?)<\/summary>/) || [])[1] || '';
        if (id && ts && !notes.has(id)) notes.set(id, { ts, status, summary: summary.slice(0, 200) });
      }
      const am = body.match(/<agent-message [^>]*>/);
      if (am && ts) messages.push({ ts, head: am[0].slice(0, 400) });
    };
    if (d.type === 'queue-operation') {
      if (typeof d.content === 'string') note(d.content);
      // 届いた文を取り出した時刻(ターンの始まり)だけを目印にする。届いた時刻は、ターンの途中のこともある
      if (ts && d.operation === 'dequeue') marks.push([ts, 'start']);
      continue;
    }
    if (d.type !== 'user' && d.type !== 'assistant') continue;
    if (!ts) continue;
    if (first === null) first = ts;
    last = ts;
    const content = d.message && d.message.content;
    if (d.type === 'assistant') {
      let used = false;
      for (const c of Array.isArray(content) ? content : []) {
        if (c.type !== 'tool_use') continue;
        used = true;
        const input = c.input || {};
        calls.set(c.id, {
          id: c.id, name: c.name, start: ts, end: null,
          bg: input.run_in_background === true,
          command: typeof input.command === 'string' ? input.command.slice(0, 3000) : undefined,
          description: input.description,
          skill: c.name === 'Skill' ? input.skill : undefined,
          args: c.name.startsWith('mcp__handoff__') ? { passed: input.passed, summary: input.summary, agent: input.agent, check: input.check } : undefined,
          subagent: c.name === 'Agent' ? input.subagent_type || 'default' : undefined,
        });
      }
      for (const c of Array.isArray(content) ? content : []) {
        if (c.type !== 'text' || typeof c.text !== 'string') continue;
        for (const m of c.text.matchAll(/(DECISION|VERDICT):\s*\**\s*(GO|NO-GO|MANUAL_VERIFY_REQUIRED|APPROVED|REJECTED)/g)) verdicts.push({ ts, kind: m[1], value: m[2] });
      }
      const stop = d.message && d.message.stop_reason;
      marks.push([ts, stop === 'end_turn' && !used ? 'end' : 'busy']);
    } else {
      if (typeof content === 'string') { note(content); prompts.push({ ts, head: content.slice(0, 300) }); }
      for (const c of Array.isArray(content) ? content : []) {
        if (c.type === 'text' && typeof c.text === 'string') { note(c.text); prompts.push({ ts, head: c.text.slice(0, 300) }); }
        if (c.type !== 'tool_result') continue;
        const call = calls.get(c.tool_use_id);
        if (!call) continue;
        call.end = ts;
        const body = text(c.content);
        call.error = c.is_error === true;
        call.head = body.slice(0, 300);
        call.tail = body.slice(-600);
        const r = d.toolUseResult;
        if (r && typeof r === 'object') {
          if (r.backgroundTaskId) { call.bg = true; call.task = r.backgroundTaskId; }
          if (r.interrupted) call.interrupted = true;
        }
        if (/running in background|バックグラウンド/i.test(call.head)) call.bg = true;
      }
      marks.push([ts, 'busy']);
    }
  }
  for (const [id, n] of notes) {
    const call = calls.get(id);
    if (call) { call.done = n.ts; call.status = n.status; }
  }
  // 動いていた区間: 目印から次の目印まで。ターンの終わり('end')の次は空き。長すぎる空きは切る
  marks.sort((a, b) => a[0] - b[0]);
  const active = [];
  const open = [...calls.values()].filter((c) => c.end !== null).map((c) => [c.start, c.end]);
  const inTool = (a, b) => open.some(([s, e]) => s <= a && b <= e);
  for (let i = 0; i + 1 < marks.length; i++) {
    const [a, kind] = marks[i];
    const b = marks[i + 1][0];
    if (kind === 'end') continue;
    if (b - a > IDLE_CAP_MS && !inTool(a, b)) continue;
    if (active.length && active[active.length - 1][1] >= a) active[active.length - 1][1] = Math.max(b, active[active.length - 1][1]);
    else active.push([a, b]);
  }
  return { file, role, ...meta, first, last, active, messages, verdicts, prompts, calls: [...calls.values()] };
}

async function main() {
  const [out, ...dirs] = process.argv.slice(2);
  for (const dir of dirs) {
    const sessions = [];
    for (const name of fs.readdirSync(dir)) {
      if (!name.endsWith('.jsonl')) continue;
      const id = name.replace(/\.jsonl$/, '');
      sessions.push(await readSession(path.join(dir, name), { session: id }));
      const sub = path.join(dir, id, 'subagents');
      if (!fs.existsSync(sub)) continue;
      for (const s of fs.readdirSync(sub)) {
        if (!s.endsWith('.jsonl')) continue;
        let meta = {};
        try { meta = JSON.parse(fs.readFileSync(path.join(sub, s.replace(/\.jsonl$/, '.meta.json')), 'utf8')); } catch { /* 無い */ }
        sessions.push(await readSession(path.join(sub, s), {
          session: s.replace(/\.jsonl$/, ''), parent: id, role: 'sub:' + (meta.agentType || '?'),
          description: meta.description, toolUseId: meta.toolUseId,
        }));
      }
    }
    fs.writeFileSync(path.join(out, path.basename(dir) + '.json'), JSON.stringify(sessions));
    console.log(path.basename(dir), sessions.length);
  }
}
main();
