#!/usr/bin/env node
// 現行仕様 (正の書類) の画面の、スマホ幅 (390x844、Android の Chrome) での配置の試験 (spec-baseline-screen の 4.2)。
//
//   cd .host/app/frontend && npm run build && NODE_PATH=/usr/local/lib/node_modules node ../../../plugins/kiro/frontend/e2e/baseline-screen.cjs
//
// ビルドした画面 (dist) を偽の kiro のプラグインの API (正の書類の 3 つの経路と、baseline_reflected のある
// スペックの詳細) と一緒に配り、スマホの画面で 3 つの画面を開いて確かめる。
//   - 一覧: 長い名前の行が横にはみ出さない (5.1)
//   - 機能の画面: 本文の枠が表示域の幅を越えない (5.2)。「変えたスペック」のリンクが表示域の中にある (5.3)
//   - スペックの画面: 「現行仕様」のリンクが表示域の中にある (5.3)
// 崩れていれば該当の要素を名指しして、終了コード 1 で終わる。画面ごとに一時フォルダの e2e-baseline-*.png に撮る。
// npm test には入れない (本体の e2e/images.cjs と同じ)。
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { openMobile, serveStatic } = require('../../../../.host/app/frontend/e2e/harness.cjs')

const PROJECT = 'demo'
const LONG = 'a-very-long-feature-name-that-would-not-fit-on-a-narrow-phone-screen-without-wrapping'
const FEATURE = 'agent-roles'
const SPEC = 'spec-as-change'

const failures = []
const check = (ok, label, detail) => {
  console.log(`${ok ? 'OK ' : 'NG '} ${label}${detail === undefined ? '' : ` ${JSON.stringify(detail)}`}`)
  if (!ok) failures.push(label)
}

// ---------------------------------------------------------------------------------------------
// 偽の /api

const page = (id, p, title) => ({ plugin: 'kiro', kind: 'page', id, path: p, title })
const requirements = [
  `# ${FEATURE} の要件`,
  '',
  '## R-1: エージェントの役割',
  '_From: spec-as-change 要件 1_',
  '',
  '#### Acceptance Criteria',
  `1. 利用者が役割を選んだとき、the Web チャット shall ${'とても長い文が続く。'.repeat(20)} (brief)`,
  '2. `a-very-long-identifier-without-any-break-points-that-should-wrap-inside-the-article-body` を読む',
  '',
  '| 回数 | スペック | 足した | 書き換えた | 消した |',
  '|---|---|---|---|---|',
  '| 1 | spec-as-change | R-1, R-2 | — | — |',
  '| 2 | role-limits-with-a-long-name | R-3 | R-1 | R-2 |',
].join('\n')
const detail = {
  name: FEATURE,
  title: 'エージェントの役割と、その受け持ちの範囲',
  updated_at: 1_765_400_000,
  documents: ['requirements.md', 'design.md'],
  changes: [
    { revision: 2, spec: 'role-limits-with-a-long-name', seeded_from: [] },
    { revision: 1, spec: SPEC, seeded_from: ['agent-roles-original-spec-with-a-long-name', 'agent-handoff'] },
  ],
}
const spec = {
  name: SPEC,
  phase: 'implementation-complete',
  approvals: { requirements: true, design: true, tasks: true },
  tasks: { state: 'counted', done: 15, total: 15 },
  updated_at: 1_765_400_000,
  change_size: 'standard',
  documents: ['requirements.md'],
  baseline_reflected: [FEATURE, LONG],
  work: null,
  waits: { approval: false, questions: [] },
  archived_at: '2026-12-22T09:00:00+00:00',
  requirements_rev: 'rev-1',
  revision: null,
}

const unknownApi = new Set()
async function fakeApi(route) {
  const { pathname } = new URL(route.request().url())
  const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  const base = `/api/plugins/kiro/projects/${PROJECT}`
  if (pathname === '/api/sessions') return json([])
  if (pathname === '/api/projects') return json({ projects: [] })
  if (pathname === '/api/health') return json({ status: 'ok', version: 'e2e' })
  if (pathname === '/api/runs') return json({})
  if (pathname === '/api/archive/counts') return json({})
  if (pathname === `/api/projects/${PROJECT}/plugins`) {
    return json({
      plugins: [{ name: 'kiro', version: '1.0.0', label: 'スペック管理(kiro)', description: '', enabled: true }],
      visible: [
        page('specs', 'specs', 'スペック'),
        page('spec', 'specs/:spec', 'スペック'),
        page('spec-doc', 'specs/:spec/:doc', 'スペック'),
        page('baseline', 'baseline', 'ドキュメント'),
        page('baseline-feature', 'baseline/:feature', 'ドキュメント'),
        page('baseline-doc', 'baseline/:feature/:doc', 'ドキュメント'),
      ],
    })
  }
  if (pathname === `${base}/baseline`) {
    return json({ features: [
      { name: FEATURE, title: detail.title, updated_at: 1_765_400_000 },
      { name: LONG, title: `${'長い題'.repeat(15)}`, updated_at: 1_765_300_000 },
    ] })
  }
  if (pathname === `${base}/baseline/${FEATURE}`) return json(detail)
  if (pathname === `${base}/baseline/${FEATURE}/documents/requirements.md`) return json({ name: 'requirements.md', text: requirements })
  if (pathname === `${base}/specs/${SPEC}`) return json(spec)
  if (pathname === `${base}/specs/${SPEC}/documents/requirements.md`) return json({ name: 'requirements.md', text: '# 要件\n\n本文' })
  if (pathname === `${base}/specs/${SPEC}/owner`) return json({ owner: null })
  unknownApi.add(pathname)
  return json({ detail: 'not found' }, 404)
}

// ---------------------------------------------------------------------------------------------
// 測り方 (ページの中で動く)

/** 横にはみ出した文書と巻き取りの領域 (書類の切り替えの列は、それ自体が横に巻き取る作りなので除く) */
function measureOverflow() {
  const out = []
  const doc = document.documentElement
  if (doc.scrollWidth > window.innerWidth) out.push({ el: 'document', scrollWidth: doc.scrollWidth })
  for (const el of document.querySelectorAll('*')) {
    if (el.closest('nav[aria-label="ドキュメント"]') || el.closest('pre, table, .overflow-x-auto')) continue
    const s = getComputedStyle(el)
    if (!['auto', 'scroll'].includes(s.overflowX) && !['auto', 'scroll'].includes(s.overflowY)) continue
    if (el.scrollWidth > el.clientWidth + 1) out.push({ el: `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 40)}`, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth })
  }
  return out
}

/** 一覧の行 (リンク) のうち、表示域や中身が横にはみ出す物 */
function measureListRows() {
  const out = []
  const rows = [...document.querySelectorAll('main ul > li > a')]
  for (const a of rows) {
    const r = a.getBoundingClientRect()
    const name = (a.textContent || '').trim().slice(0, 30)
    if (r.left < -0.5 || r.right > window.innerWidth + 0.5) out.push(`「${name}」の行が表示域の外へはみ出す (left=${Math.round(r.left)}, right=${Math.round(r.right)})`)
    for (const el of a.querySelectorAll('*')) {
      const e = el.getBoundingClientRect()
      if (e.right > r.right + 0.5) out.push(`「${name}」の行の中身が右へはみ出す (right=${Math.round(e.right)}, 行=${Math.round(r.right)})`)
    }
  }
  return { count: rows.length, out }
}

/** 測る物が出そろったか (selector の要素が count 個、text があればその文が出ている) と、字体の読み込みが済んだか */
function ready({ selector, count, text }) {
  if (document.fonts.status !== 'loaded') return false
  if (document.querySelectorAll(selector).length !== count) return false
  return !text || (document.querySelector('main')?.textContent || '').includes(text)
}

/** 決まった時間ではなく、測る物が描かれるのを待つ。出そろわなければそのまま測り、数の違いを NG で名指しする */
const settled = (tab, arg) => tab.waitForFunction(ready, arg, { timeout: 15000, polling: 'raf' }).catch(() => {})

/** 要素の矩形が表示域の幅に収まるか */
function measureBoxes(selector) {
  return [...document.querySelectorAll(selector)].map((el) => {
    const r = el.getBoundingClientRect()
    return {
      text: (el.textContent || '').trim().slice(0, 40),
      left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width),
      inside: r.left >= -0.5 && r.right <= window.innerWidth + 0.5 && r.width > 0,
    }
  })
}

// ---------------------------------------------------------------------------------------------

async function main() {
  const dist = path.join(__dirname, '..', '..', '..', '..', '.host', 'app', 'frontend', 'dist')
  if (!fs.existsSync(path.join(dist, 'index.html'))) {
    check(false, 'dist がありません。先に npm run build')
    process.exit(1)
  }
  const server = await serveStatic(dist)
  const shot = (name) => path.join(os.tmpdir(), `e2e-baseline-${name}.png`)
  const { page: tab, errors, close } = await openMobile(`${server.url}/projects/${PROJECT}/baseline`, { routes: { '**/api/**': fakeApi } })
  try {
    // 一覧 (5.1)
    await tab.getByRole('heading', { level: 1, name: 'ドキュメント' }).waitFor({ timeout: 15000 })
    await settled(tab, { selector: 'main ul > li > a', count: 2 })
    const list = await tab.evaluate(measureListRows)
    check(list.count === 2, '一覧に機能の行が 2 つ出る', { rows: list.count })
    check(list.out.length === 0, '一覧の長い名前の行が横にはみ出さない', list.out.length ? list.out : undefined)
    const listOverflow = await tab.evaluate(measureOverflow)
    check(listOverflow.length === 0, '一覧で横に巻き取らない', listOverflow.length ? listOverflow : undefined)
    await tab.screenshot({ path: shot('list'), fullPage: true })

    // 機能の画面 (5.2、5.3)
    await tab.goto(`${server.url}/projects/${PROJECT}/baseline/${FEATURE}`, { waitUntil: 'load' })
    await tab.getByRole('heading', { level: 1, name: FEATURE, exact: true }).waitFor({ timeout: 15000 })
    // 「変えたスペック」のリンクと、本文 (要件の書類) の長い識別子が出るまで
    await settled(tab, {
      selector: 'section[aria-labelledby="baseline-changes"] a', count: 4,
      text: 'a-very-long-identifier-without-any-break-points',
    })
    const article = await tab.evaluate(measureBoxes, 'article')
    check(article.length === 1 && article[0].inside, '機能の画面の本文の枠が表示域の幅を越えない', article)
    const featureOverflow = await tab.evaluate(measureOverflow)
    check(featureOverflow.length === 0, '機能の画面で横に巻き取らない', featureOverflow.length ? featureOverflow : undefined)
    const changeLinks = await tab.evaluate(measureBoxes, 'section[aria-labelledby="baseline-changes"] a')
    check(changeLinks.length === 4 && changeLinks.every((l) => l.inside), '「変えたスペック」のリンクが表示域の中にある',
      changeLinks.filter((l) => !l.inside).length ? changeLinks : { links: changeLinks.length })
    await tab.screenshot({ path: shot('feature'), fullPage: true })

    // スペックの画面 (5.3)
    await tab.goto(`${server.url}/projects/${PROJECT}/specs/${SPEC}`, { waitUntil: 'load' })
    await tab.getByRole('heading', { level: 1, name: SPEC, exact: true }).waitFor({ timeout: 15000 })
    await settled(tab, { selector: 'header a[href*="/baseline/"]', count: 2 })
    const reflected = await tab.evaluate(measureBoxes, 'header a[href*="/baseline/"]')
    check(reflected.length === 2 && reflected.every((l) => l.inside), 'スペックの画面の「現行仕様」のリンクが表示域の中にある',
      reflected.filter((l) => !l.inside).length ? reflected : { links: reflected.length })
    const specOverflow = await tab.evaluate(measureOverflow)
    check(specOverflow.length === 0, 'スペックの画面で横に巻き取らない', specOverflow.length ? specOverflow : undefined)
    await tab.screenshot({ path: shot('spec'), fullPage: true })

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
