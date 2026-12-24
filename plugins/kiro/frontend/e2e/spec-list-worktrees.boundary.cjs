#!/usr/bin/env node
// スペック一覧の作業中の行の通しの試験 (spec-ownership の 7.1〜7.3)。スマホ 390x844 と PC 1280x800。
//
//   cd .host/app/frontend && npm run build && NODE_PATH=/usr/local/lib/node_modules node ../../../plugins/kiro/frontend/e2e/spec-list-worktrees.boundary.cjs
//
// 名前の boundary は、本物のプロセス (バックエンドの uvicorn と、会話を作る python) を起動する印。
// backend の依存 (scripts/host setup が入れる) が要る。バックエンドの起動は、起動完了の出力の行を待つ。
// 一時フォルダに作業場 (git のリポジトリのプロジェクト demo) と設定の置き場を作り、本物のバックエンドをそこで立てる。
// 立てる前に、会話を 1 つ作業用フォルダで始め、スペック owned に書いたことを知らせる (本物のワークツリーができ、
// 進めている会話の記録に入る。最初のメッセージは送らない)。作業用フォルダのスペックは本体と同じ中身のまま (書き換えない)。ビルドした画面 (dist) を配り、/api を
// そのバックエンドに渡して、スペック一覧を開いて確かめる。
//   - 会話の写しのスペック owned が、変更が無くても「作業中 · <会話の題>」の行に出る。本体の行は出ない
//   - 本体にだけあるスペックの行には印が無く、リンクに会話の指定が付かない
//   - 文書と巻き取りの領域、印、行が横にはみ出さない
//   - 作業中の行を押すと、会話の指定 (?agent=<id>) 付きの書類の画面に移り、写しであることと本文が出る
// 崩れていれば該当の要素を名指しして、終了コード 1 で終わる。最後の画面を一時フォルダの
// e2e-spec-list-worktrees-<幅>.png に撮る。npm test には入れない (spec-size.cjs と同じ)。
const fs = require('node:fs')
const http = require('node:http')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { spawn, spawnSync } = require('node:child_process')
const { DESKTOP, MOBILE, openMobile, serveStatic } = require('../../../../.host/app/frontend/e2e/harness.cjs')

const PROJECT = 'demo'
const SPEC = 'owned'
const TITLE = 'カートの一覧を直したい'
const BACKEND = path.join(__dirname, '..', '..', '..', '..', '.host', 'app', 'backend')

const failures = []
const check = (ok, label, detail) => {
  console.log(`${ok ? 'OK ' : 'NG '} ${label}${detail === undefined ? '' : ` ${JSON.stringify(detail)}`}`)
  if (!ok) failures.push(label)
}

// ---------------------------------------------------------------------------------------------
// 作業場と、スペックを進めている会話

function git(cwd, ...args) {
  const done = spawnSync('git', ['-c', 'user.name=e2e', '-c', 'user.email=e2e@example.com', ...args], { cwd, encoding: 'utf8' })
  if (done.status !== 0) throw new Error(`git ${args.join(' ')}: ${done.stderr}`)
}

function put(file, text) {
  fs.mkdirSync(path.dirname(file), { recursive: true })
  fs.writeFileSync(file, text)
}

function makeWorkspace(base) {
  const project = path.join(base, 'workspace', PROJECT)
  fs.mkdirSync(project, { recursive: true })
  git(project, 'init', '-q', '-b', 'main')
  put(path.join(project, '.kiro/specs', SPEC, 'spec.json'), '{"phase": "requirements-generated", "approvals": {}}\n')
  put(path.join(project, '.kiro/specs', SPEC, 'requirements.md'), '# owned の要件\n\n会話の写しから読む本文。\n')
  put(path.join(project, '.kiro/specs/main-only/requirements.md'), '# 本体だけ\n')
  git(project, 'add', '-A')
  git(project, 'commit', '-q', '-m', '最初')
}

// 画面から始めたのと同じ形の会話を作業用フォルダで始め、そのフォルダのスペックに書いたことを知らせる
// (本物の道筋で、進めている会話の記録に入る。最初のメッセージは送らない)
const SETUP = `
import json, uuid
from pathlib import Path
import app.main
from app import chats, titles, write_watch

sid = str(uuid.uuid4())
chats.begin(sid, ${JSON.stringify(PROJECT)}, worktree=True)
titles.set_title(sid, ${JSON.stringify(TITLE)})
worktree = chats.get(sid).worktree
write_watch.wrote(sid, str(Path(worktree) / ".kiro/specs" / ${JSON.stringify(SPEC)} / "requirements.md"), "Write")
print(json.dumps({"id": sid, "worktree": worktree}, ensure_ascii=False))
`

function startChat(env) {
  const done = spawnSync('uv', ['run', '--quiet', 'python', '-c', SETUP], { cwd: BACKEND, env, encoding: 'utf8' })
  if (done.status !== 0) throw new Error(`会話を作れません: ${done.stderr}`)
  return JSON.parse(done.stdout.trim().split('\n').pop())
}

// ---------------------------------------------------------------------------------------------
// 本物のバックエンドと、/api をそこへ渡す口

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer()
    server.on('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address()
      server.close(() => resolve(port))
    })
  })
}

async function startBackend(env) {
  const port = await freePort()
  const child = spawn('uv', ['run', '--quiet', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(port)],
    { cwd: BACKEND, env, stdio: ['ignore', 'ignore', 'pipe'] })
  const url = `http://127.0.0.1:${port}`
  let log = ''
  child.stderr.on('data', (chunk) => { log += chunk })
  // 見回りはせず、uvicorn が起動を終えて待ち受けを始めたときに標準誤差に出す「Uvicorn running on <url>」の行を待つ。
  // その前に終われば立たなかったとする (行が出ないまま 60 秒たてば止める。待つためではなく、止まったままにしない守り)
  const up = await new Promise((resolve) => {
    const guard = setTimeout(() => child.kill('SIGTERM'), 60000)
    const done = (ok) => {
      clearTimeout(guard)
      child.stderr.off('data', onData)
      child.off('exit', onExit)
      resolve(ok)
    }
    const onData = () => { if (log.includes(`Uvicorn running on ${url}`)) done(true) }
    const onExit = () => done(false)
    child.stderr.on('data', onData)
    child.once('exit', onExit)
  })
  const health = up && await new Promise((resolve) => {
    http.get(`${url}/api/health`, (res) => { res.resume(); resolve(res.statusCode === 200) }).on('error', () => resolve(false))
  })
  if (!health) {
    child.kill('SIGTERM')
    throw new Error(`バックエンドが立ちません:\n${log.slice(-2000)}`)
  }
  // 止まるのを待ってから一時フォルダを消す (5 秒で止まらなければ SIGKILL)
  const stop = () => new Promise((resolve) => {
    if (child.exitCode !== null) return resolve()
    const timer = setTimeout(() => child.kill('SIGKILL'), 5000)
    child.once('exit', () => { clearTimeout(timer); resolve() })
    child.kill('SIGTERM')
  })
  return { url, port, stop }
}

function proxyTo(port) {
  return (req, res, url) => {
    const upstream = http.request(
      { host: '127.0.0.1', port, path: `${url.pathname}${url.search}`, method: req.method, headers: req.headers },
      (answer) => {
        res.writeHead(answer.statusCode ?? 502, answer.headers)
        answer.pipe(res)
      },
    )
    upstream.on('error', () => { res.writeHead(502); res.end() })
    req.pipe(upstream)
  }
}

// ---------------------------------------------------------------------------------------------
// 測り方 (ページの中で動く)

/** 横にはみ出した文書・巻き取りの領域と、一覧の行・印 */
function measure() {
  const out = []
  const doc = document.documentElement
  if (doc.scrollWidth > window.innerWidth) out.push({ el: 'document', scrollWidth: doc.scrollWidth })
  for (const el of document.querySelectorAll('*')) {
    const s = getComputedStyle(el)
    if (!['auto', 'scroll'].includes(s.overflowX) && !['auto', 'scroll'].includes(s.overflowY)) continue
    if (el.scrollWidth > el.clientWidth + 1) out.push({ el: `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)}`, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth })
  }
  const links = [...document.querySelectorAll('a[href*="/specs/"]')].filter((a) => a.closest('li'))
  const rows = links.map((a) => {
    const r = a.getBoundingClientRect()
    const badge = [...a.querySelectorAll('span')].find((s) => (s.textContent || '').startsWith('作業中 · '))
    const b = badge?.getBoundingClientRect()
    return {
      href: a.getAttribute('href'),
      badge: badge ? badge.textContent : null,
      badgeVisible: Boolean(b && b.width > 0 && b.height > 0),
      overflow: r.right > window.innerWidth + 0.5 || (b ? b.right > r.right + 0.5 || badge.scrollWidth > badge.clientWidth + 1 : false),
    }
  })
  return { out, rows }
}

// ---------------------------------------------------------------------------------------------

async function run(dist, backend, chat, label, device) {
  const server = await serveStatic(dist, { api: proxyTo(backend.port) })
  const { page, errors, close } = await openMobile(`${server.url}/projects/${PROJECT}/specs`, { device })
  try {
    // 決まった時間ではなく、一覧の 2 行と作業中の印が描かれ、字体の読み込みが済むのを待つ。
    // 出そろわなければそのまま測り、違いを NG で名指しする
    await page.waitForFunction((badge) => {
      if (document.fonts.status !== 'loaded') return false
      const links = [...document.querySelectorAll('a[href*="/specs/"]')].filter((a) => a.closest('li'))
      return links.length === 2 && links.some((a) => [...a.querySelectorAll('span')].some((s) => s.textContent === badge))
    }, `作業中 · ${TITLE}`, { timeout: 15000, polling: 'raf' }).catch(() => {})
    const { out, rows } = await page.evaluate(measure)
    check(out.length === 0, `${label}: 横に巻き取らない`, out.length ? out : undefined)
    check(rows.length === 2, `${label}: 一覧が 2 行出る (会話の写しの行と本体だけの行)`, rows)
    const byHref = Object.fromEntries(rows.map((r) => [r.href, r]))
    const owned = byHref[`/projects/${PROJECT}/specs/${SPEC}?agent=${chat.id}`]
    const main = byHref[`/projects/${PROJECT}/specs/main-only`]
    check(Boolean(owned?.badgeVisible) && owned.badge === `作業中 · ${TITLE}`,
      `${label}: 変更の無い会話の写しのスペックが作業中の行に出て、リンクに会話の指定が付く`, owned ?? rows)
    check(!byHref[`/projects/${PROJECT}/specs/${SPEC}`], `${label}: 会話の写しのスペックの本体の行は出ない`)
    check(Boolean(main) && main.badge === null, `${label}: 本体だけの行には印が無く、リンクに指定が付かない`, main)
    check(rows.every((r) => !r.overflow), `${label}: 行と印が横にはみ出さない`, rows.filter((r) => r.overflow))
    await page.screenshot({ path: path.join(os.tmpdir(), `e2e-spec-list-worktrees-${device.viewport.width}.png`), fullPage: true })

    // 作業中の行を押すと、会話の指定付きの書類の画面に移り、写しであることと写しの本文が出る
    const target = page.locator(`a[href="/projects/${PROJECT}/specs/${SPEC}?agent=${chat.id}"]`)
    if ((await target.count()) === 0) {
      check(false, `${label}: 作業中の行から写しの書類が開く`, '?agent 付きのリンクがありません')
      return
    }
    await target.click()
    await page.waitForURL((url) => url.pathname === `/projects/${PROJECT}/specs/${SPEC}`, { timeout: 10000 }).catch(() => {})
    const url = new URL(page.url())
    check(url.searchParams.get('agent') === chat.id, `${label}: 作業中の行を押すと ?agent 付きの書類の画面に移る`, `${url.pathname}${url.search}`)
    const shown = (locator) => locator.first().waitFor({ state: 'visible', timeout: 10000 }).then(() => true, () => false)
    const note = await shown(page.getByText(/のコピーです/))
    check(note, `${label}: 書類の画面に、ブランチの写しであることが出る`)
    const text = await shown(page.getByText('会話の写しから読む本文。'))
    check(text, `${label}: 書類の画面に、写しの本文が出る`)
    const back = page.getByRole('link', { name: /^会話に戻る: / })
    const backHref = await back.getAttribute('href', { timeout: 10000 }).catch(() => null)
    check(backHref === `/chat/${chat.id}`, `${label}: 「会話に戻る」は進めている会話を指す`, backHref)
    check(errors.length === 0, `${label}: 画面の中のエラーが無い`, errors.length ? errors.slice(0, 5) : undefined)
  } finally {
    await close()
    await server.close()
  }
}

async function main() {
  const dist = path.join(__dirname, '..', '..', '..', '..', '.host', 'app', 'frontend', 'dist')
  if (!fs.existsSync(path.join(dist, 'index.html'))) {
    check(false, 'dist がありません。先に npm run build')
    process.exit(1)
  }
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'e2e-spec-ownership-'))
  // 本物の設定 (store.json、仕事の記録) と作業場には触れない
  const env = {
    ...process.env,
    AGENT_WORKSPACE: path.join(base, 'workspace'),
    CLAUDE_CONFIG_DIR: path.join(base, 'config'),
    HOME: path.join(base, 'home'),
    GIT_CONFIG_NOSYSTEM: '1',
  }
  fs.mkdirSync(env.CLAUDE_CONFIG_DIR, { recursive: true })
  fs.mkdirSync(env.HOME, { recursive: true })
  let backend
  try {
    makeWorkspace(base)
    const chat = startChat(env)
    check(Boolean(chat.worktree) && fs.existsSync(chat.worktree), '会話の作業用フォルダができる', chat)
    backend = await startBackend(env)
    await run(dist, backend, chat, 'スマホ 390x844', MOBILE)
    await run(dist, backend, chat, 'PC 1280x800', DESKTOP)
  } finally {
    await backend?.stop()
    fs.rmSync(base, { recursive: true, force: true })
  }
  console.log(failures.length ? `\nNG ${failures.length} 件` : '\nすべて OK')
  process.exit(failures.length ? 1 : 0)
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
