#!/usr/bin/env node
// スペック一覧の、スマホ幅(390x844、Android の Chrome)での配置の試験 (small-change-flow の 6.6)。
//
//   cd .host/app/frontend && npm run build && NODE_PATH=/usr/local/lib/node_modules node ../../../plugins/kiro/frontend/e2e/spec-size.cjs
//
// ビルドした画面 (dist) を偽の kiro のプラグインの API (/api/plugins/kiro/projects/<p>/specs) と一緒に配り、
// スマホの画面でスペック一覧 (kiro のプラグインの画面) を開いて確かめる。
// 偽の一覧は、小さな変更 (small)・ふつうの変更 (standard)・規模の記録なしの 3 つのスペックを返す。
//   - 文書と巻き取りの領域の横幅が表示域を越えない
//   - 進み具合の各項目が、横にはみ出さない
//   - small の行に「小さな変更」が出る
// 崩れていれば該当の要素を名指しして、終了コード 1 で終わる。最後の画面を一時フォルダの e2e-spec-size.png に撮る。
// npm test には入れない (本体の e2e/images.cjs と同じ)。
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { openMobile, serveStatic } = require('../../../../.host/app/frontend/e2e/harness.cjs')

const PROJECT = 'demo'

const failures = []
const check = (ok, label, detail) => {
  console.log(`${ok ? 'OK ' : 'NG '} ${label}${detail === undefined ? '' : ` ${JSON.stringify(detail)}`}`)
  if (!ok) failures.push(label)
}

// ---------------------------------------------------------------------------------------------
// 偽の /api

const approvals = (requirements, design, tasks) => ({ requirements, design, tasks })
// 進行中の一覧に出る行に共通の欄(会話も待ちも無く、アーカイブしていない)
const IN_PROGRESS = { split: false, work: null, waits: { approval: false, questions: [] }, archived_at: null }
const specs = [
  {
    name: 'small-change-with-a-rather-long-feature-name',
    phase: 'requirements-generated',
    approvals: approvals(true, false, false),
    tasks: { state: 'none', done: 0, total: 0 },
    updated_at: 1_765_400_000,
    change_size: 'small',
    ...IN_PROGRESS,
  },
  {
    name: 'standard-change',
    phase: 'tasks-generated',
    approvals: approvals(true, true, true),
    tasks: { state: 'counted', done: 12, total: 26 },
    updated_at: 1_765_300_000,
    change_size: 'standard',
    ...IN_PROGRESS,
  },
  {
    name: 'spec-without-size',
    phase: 'implementation-complete',
    approvals: approvals(true, true, true),
    tasks: { state: 'counted', done: 8, total: 8 },
    updated_at: 1_765_200_000,
    change_size: null,
    ...IN_PROGRESS,
  },
]

const unknownApi = new Set()
async function fakeApi(route) {
  const { pathname } = new URL(route.request().url())
  const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  if (pathname === '/api/sessions') return json([])
  if (pathname === '/api/projects') return json({ projects: [] })
  if (pathname === '/api/health') return json({ status: 'ok', version: 'e2e' })
  if (pathname === '/api/runs') return json({})
  // サイドバーのプロジェクトごとのアーカイブの数 (archive の画面)
  if (pathname === '/api/archive/counts') return json({})
  // スペック一覧は kiro のプラグインの画面。プロジェクトで kiro を出す物にし、一覧はプラグインの API で返す
  if (pathname === `/api/projects/${PROJECT}/plugins`) {
    return json({
      plugins: [{ name: 'kiro', version: '1.0.0', label: 'スペック管理(kiro)', description: '', enabled: true }],
      visible: [{ plugin: 'kiro', kind: 'page', id: 'specs', path: 'specs', title: 'スペック' }],
    })
  }
  if (pathname === `/api/plugins/kiro/projects/${PROJECT}/specs`) return json({ specs })
  unknownApi.add(pathname)
  return json({ detail: 'not found' }, 404)
}

// ---------------------------------------------------------------------------------------------
// 測り方 (ページの中で動く)

/** 横にはみ出した巻き取りの領域 */
function measureOverflow() {
  const out = []
  const doc = document.documentElement
  if (doc.scrollWidth > window.innerWidth) out.push({ el: 'document', scrollWidth: doc.scrollWidth })
  for (const el of document.querySelectorAll('*')) {
    const s = getComputedStyle(el)
    if (!['auto', 'scroll'].includes(s.overflowX) && !['auto', 'scroll'].includes(s.overflowY)) continue
    if (el.scrollWidth > el.clientWidth + 1) out.push({ el: `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)}`, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth })
  }
  return out
}

/** 進み具合の各項目。行ごとの文と、表示域や親の右へはみ出した項目 */
function measureProgress() {
  const lists = [...document.querySelectorAll('ul[aria-label="進み具合"]')]
  const rows = lists.map((list) => (list.textContent || '').replace(/\s+/g, ' ').trim())
  const out = []
  lists.forEach((list, i) => {
    const parent = list.getBoundingClientRect()
    for (const li of list.querySelectorAll(':scope > li')) {
      const r = li.getBoundingClientRect()
      const label = (li.querySelector('[data-label]')?.textContent || '').trim()
      if (r.right > window.innerWidth + 0.5 || r.right > parent.right + 0.5) {
        out.push(`${i + 1} 行目の「${label}」の項目が右へはみ出す (right=${Math.round(r.right)}, 親=${Math.round(parent.right)})`)
      }
      if (li.scrollWidth > li.clientWidth + 1) out.push(`${i + 1} 行目の「${label}」の項目の中身が横にはみ出す`)
    }
  })
  return { rows, out }
}

// ---------------------------------------------------------------------------------------------

async function main() {
  const dist = path.join(__dirname, '..', '..', '..', '..', '.host', 'app', 'frontend', 'dist')
  if (!fs.existsSync(path.join(dist, 'index.html'))) {
    check(false, 'dist がありません。先に npm run build')
    process.exit(1)
  }
  const server = await serveStatic(dist)
  const { page, errors, close } = await openMobile(`${server.url}/projects/${PROJECT}/specs`, { routes: { '**/api/**': fakeApi } })
  try {
    // 決まった時間ではなく、3 つのスペックの進み具合が描かれ、字体の読み込みが済むのを待つ。
    // 出そろわなければそのまま測り、行の数の違いを NG で名指しする
    await page.waitForFunction(
      (count) => document.fonts.status === 'loaded' && document.querySelectorAll('ul[aria-label="進み具合"]').length === count,
      specs.length, { timeout: 15000, polling: 'raf' },
    ).catch(() => {})

    const overflow = await page.evaluate(measureOverflow)
    check(overflow.length === 0, '横に巻き取らない(文書と巻き取りの領域の幅が表示域を越えない)', overflow.length ? overflow : undefined)

    const progress = await page.evaluate(measureProgress)
    check(progress.rows.length === 3, '進み具合が 3 行出る', { rows: progress.rows.length })
    check(progress.out.length === 0, '進み具合の各項目が横にはみ出さない', progress.out.length ? progress.out : undefined)
    const smallRow = progress.rows.find((row) => row.includes('小さな変更'))
    check(Boolean(smallRow) && !/タスク/.test(smallRow.replace('設計とタスクは書かない', '')), 'small の行に「小さな変更」が出て、タスクの数は出ない', smallRow)
    check(progress.rows.filter((row) => row.includes('小さな変更')).length === 1, '「小さな変更」は small の行だけに出る')

    await page.screenshot({ path: path.join(os.tmpdir(), 'e2e-spec-size.png'), fullPage: true })
    check(errors.length === 0, '画面の中のエラーが無い', errors.length ? errors.slice(0, 5) : undefined)
  } finally {
    await close()
    await server.close()
  }
  if (unknownApi.size) console.log(`(偽の /api に無い口: ${[...unknownApi].join(', ')})`)
  console.log(failures.length ? `\nNG ${failures.length} 件` : '\nすべて OK')
  process.exit(failures.length ? 1 : 0)
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
