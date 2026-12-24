#!/usr/bin/env node
// 会話の QA のボタンから QA に答える画面へ移り、答えて送るまでの試験。画面なしの Chromium で動かす。
//
//   cd .host/app/frontend && npm run build && NODE_PATH=/usr/local/lib/node_modules node ../../../plugins/kiro/frontend/e2e/qa-page.cjs [画像を置くフォルダ]
//
// ビルドした画面 (dist) を偽の /api と一緒に配り、PC (1920x1032、マウス) とスマホ (390x844、Android の Chrome の指) の両方で、
// 会話の画面から次の順に確かめる (qa-panel-removal の要件の番号)。
//   - 入力欄に文を書いて画像を添え、「QA」のボタンを押すと、横のパネルを出さずに QA に答える画面へ移る (1.1、1.2)
//   - ブラウザの「戻る」で会話に戻ると、文と画像が残っている (1.4)
//   - 選択肢と「その他」の行が、推奨・結論より下にあり、「その他」の文字と入力欄が、押さなくても見える (16.1、17.1)。
//     取り下げた質問には、選択肢も「その他」の行も出ない
//   - 開いている間に足された質問が、操作しなくても出る (12.2)
//   - 本文をスクロールしても、スマホの高さを 480px に縮めても、送信の帯の数とボタンが欠けない (7.11、7.12)
//   - QA に答える画面とスペックの画面の「QA」が、横にはみ出さない (9.11、10.7、13.2)
//   - 答えて「回答を送信」を押すと、担当の会話へ送られ、画面は移らずに「送信しました」と出る (7.2)
// 場面ごとに OK/NG を出し、どれかが外れたら終了コード 1 で終わる。途中の画面を画像に残す
// (既定は一時フォルダ。qa-page-<幅>-<場面>.png)。npm test には入れない (images.cjs と同じ)。
const os = require('node:os')
const path = require('node:path')
const { DESKTOP, MOBILE, openMobile, serveStatic, waitFrames } = require('../../../../.host/app/frontend/e2e/harness.cjs')

const SESSION = 's1'
/** スペックの担当の会話。作業用フォルダで動いている (開いている会話とは別の、同じ仕事の会話) */
const OWNER = 's2'
const PROJECT = 'demo'
const OUT = path.resolve(process.argv[2] ?? os.tmpdir())
const PC = { ...DESKTOP, viewport: { width: 1920, height: 1032 }, screen: { width: 1920, height: 1032 } }

const failures = []
const check = (ok, label, detail) => {
  console.log(`${ok ? 'OK ' : 'NG '} ${label}${detail === undefined ? '' : ` ${JSON.stringify(detail)}`}`)
  if (!ok) failures.push(label)
}

// ---------------------------------------------------------------------------------------------
// 偽の /api

const background = '決めたいこと: 保存先を決めます。\n\n今の状態:\n- 今はブラウザの中だけに残しています。\n'
/** QA の記録の初めの内容。幅ごとに写しを作って使う */
const initialRecord = {
  path: '.kiro/specs/demo/qa',
  interview: null,
  interview_problems: [],
  questions: [
    {
      kind: 'question', id: 'Q-01', title: '保存先', status: '回答済', select: 'single', background,
      question: '保存先はどこにしますか。', why: 'バックアップの手順が変わります。',
      choices: [
        { id: 'A', text: 'ローカルのディスク。費用はかからない。', recommended: true, selected: true },
        { id: 'B', text: 'クラウド。月に少し費用がかかる。', recommended: false, selected: false },
      ],
      recommendation: 'A。費用がかからないからです。', answer: '', conclusion: 'ローカルのディスクに置く。',
      history: [], rev: '1',
    },
    {
      kind: 'question', id: 'Q-02', title: '対応する形式', status: '未回答', select: 'multi',
      background: '決めたいこと: 読み込む形式を決めます。\n\n今の状態:\n- JSON だけを読めます。\n',
      question: 'どの形式に対応しますか。', why: '読み込める物が変わります。',
      choices: [
        { id: 'A', text: 'JSON。今のまま。', recommended: true, selected: false },
        { id: 'B', text: 'YAML。手で書きやすい。', recommended: true, selected: false },
        { id: 'C', text: 'CSV。表計算から出せる。', recommended: false, selected: false },
      ],
      recommendation: 'A と B。手で書く人が多いからです。', answer: '', conclusion: '', history: [], rev: '1',
    },
    {
      kind: 'question', id: 'Q-03', title: '旧方式の扱い', status: '取り下げ', select: 'single',
      background: '決めたいこと: 旧方式を残すかを決めます。\n\n今の状態:\n- 旧方式は使われていません。\n',
      question: '旧方式を残しますか。', why: '残す作業が要るかが変わります。',
      choices: [
        { id: 'A', text: '残す。', recommended: false, selected: false },
        { id: 'B', text: '消す。', recommended: true, selected: false },
      ],
      recommendation: 'B。', answer: '', conclusion: '要件が変わり、決める必要が無くなった。',
      history: [{ date: '2026-12-01', note: '取り下げ: 要件が変わった' }], rev: '1',
    },
  ],
}

/** 画面を開いている間に、エージェントが足す質問 */
const addedQuestion = {
  kind: 'question', id: 'Q-04', title: '足された質問', status: '未回答', select: null,
  background: '決めたいこと: 途中で気づいたことを決めます。\n', question: 'ファイルの名前は何にしますか。', why: '読み込む側の設定が変わります。',
  choices: [], recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
}

const session = (id, title) => ({ session_id: id, title, last_modified: 9, project: PROJECT, agent_id: null, started: true })
const restingState = { messages: [], older: false, backlog: [], status: 'idle', working: false, inbox: [], tasks: [], capabilities: null, last_turn: null, after: 0 }
const spec = {
  name: 'demo', phase: 'requirements-generated', approvals: { requirements: false, design: false, tasks: false },
  tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1, change_size: null, documents: ['requirements.md', 'qa'],
  waits: { approval: false, questions: ['Q-02'] }, work: { session: OWNER, title: '担当の会話', worktree: true }, archived_at: null,
  requirements_rev: 'r', revision: null, baseline_reflected: [],
}
const page = (id, at, title) => ({ plugin: 'kiro', kind: 'page', id, path: at, title })

const unknownApi = new Set()
/** 偽の /api。QA の記録 (record) は試験の側から書き換えられる。saves は保存された回答、sent は送られたメッセージ */
function createApi() {
  const record = structuredClone(initialRecord)
  const saves = []
  const sent = []
  const fixed = {
    '/api/sessions': [session(SESSION, '相談の会話'), session(OWNER, '担当の会話')],
    '/api/projects': { projects: [{ name: PROJECT, label: null, branch: 'main', agents: 1, sessions: 2, last_modified: 1 }] },
    '/api/health': { status: 'ok', version: 'e2e' },
    '/api/runs': {},
    '/api/usage': [],
    '/api/archive/counts': {},
    '/api/chat/options': { models: [{ id: 'test', label: 'Test', efforts: ['high'] }], default_model: 'test', default_effort: 'high' },
    [`/api/projects/${PROJECT}/running`]: { running: true },
    [`/api/projects/${PROJECT}/plugins`]: {
      plugins: [{ name: 'kiro', version: '1.1.0', label: 'スペック管理(kiro)', description: '', enabled: true }],
      visible: [
        { plugin: 'kiro', kind: 'sidebar', id: 'qa', label: 'QA', page: 'qa', path: 'qa' },
        { plugin: 'kiro', kind: 'slot', id: 'qa', slot: 'chat.panel', label: 'QA' },
        page('qa', 'qa', 'QA'), page('qa-spec', 'qa/:spec', 'QA'), page('spec-doc', 'specs/:spec/:doc', 'スペック'),
      ],
    },
    [`/api/plugins/kiro/projects/${PROJECT}/specs`]: { specs: [spec] },
    [`/api/plugins/kiro/projects/${PROJECT}/specs/demo`]: spec,
    [`/api/plugins/kiro/projects/${PROJECT}/specs/demo/owner`]: { owner: { agent: OWNER, name: '担当の会話', ended: false, orchestrating: false } },
  }
  for (const id of [SESSION, OWNER]) {
    Object.assign(fixed, {
      [`/api/sessions/${id}/state`]: restingState,
      [`/api/sessions/${id}/model`]: { model: 'test', effort: 'high' },
      [`/api/sessions/${id}/autocompact`]: { choice: 'auto', chosen: false, active: null, next: { choice: 'auto', tokens: 400000, reason: null }, pending: false },
      [`/api/sessions/${id}/commands`]: [],
      [`/api/sessions/${id}/summary`]: { tasks: [], seq: 0 },
      [`/api/sessions/${id}/info`]: {
        project: PROJECT, worktree: id === OWNER ? { path: '/w', branch: 'agent/demo', exists: true } : null, ended: false, archived_at: null, blocked: null,
      },
    })
  }

  /** 保存: 送られた回答で質問を置き換え、版を進める */
  function save(id, body) {
    saves.push({ id, ...body })
    const found = record.questions.find((q) => q.id === id)
    found.choices = found.choices.map((c) => ({ ...c, selected: body.selected?.includes(c.id) ?? c.selected }))
    Object.assign(found, { answer: body.answer, status: '回答済', rev: String(Number(found.rev) + 1) })
    return found
  }

  async function handle(route) {
    const request = route.request()
    const { pathname } = new URL(request.url())
    const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    if (Object.hasOwn(fixed, pathname)) return json(fixed[pathname])
    // 出力の購読は開いたままにする (応答を返さない)。終わらせると画面が張り直しを繰り返す
    if (/^\/api\/sessions\/[^/]+\/events$/.test(pathname)) return undefined
    const message = pathname.match(/^\/api\/sessions\/([^/]+)\/messages$/)
    if (message && request.method() === 'POST') {
      sent.push({ to: message[1], ...request.postDataJSON() })
      return json({ session_id: message[1], item_id: 'i1', after: 1 })
    }
    if (pathname === `/api/plugins/kiro/sessions/${SESSION}/summary`) {
      const qa = { path: record.path, folder: record.path, revision: 1 }
      const unanswered = record.questions.filter((q) => q.status === '未回答').length
      return json({
        qa, qas: [{ ...qa, name: 'demo', unanswered, own: false, agent: OWNER }], specs: [], unanswered, orchestrating: false, worktree_agent: null,
      })
    }
    const qaRoot = `/api/plugins/kiro/projects/${PROJECT}/specs/demo/qa`
    if (pathname === qaRoot) return json(record)
    if (pathname.startsWith(`${qaRoot}/answers/`) && request.method() === 'PUT') {
      return json(save(pathname.slice(qaRoot.length + '/answers/'.length), request.postDataJSON()))
    }
    unknownApi.add(pathname)
    return json({ detail: 'not found' }, 404)
  }
  return { record, saves, sent, handle }
}

// ---------------------------------------------------------------------------------------------
// 確かめ

/** QA に答える画面の、質問 1 つの欄と「その他」の行の位置と見え方 (ページの中で動く) */
function measure(title) {
  const article = [...document.querySelectorAll('article')].find((a) => a.querySelector('h3')?.textContent?.includes(title))
  if (!article) return null
  const top = (el) => (el ? el.getBoundingClientRect().top : null)
  const heading = (name) => [...article.querySelectorAll('h4')].find((h) => h.textContent === name) ?? null
  const fieldset = article.querySelector('fieldset')
  const row = article.querySelector('[data-testid="qa-other-row"]')
  const label = row ? [...row.querySelectorAll('label')].find((l) => l.textContent === 'その他') : null
  const field = row?.querySelector('textarea') ?? null
  const shown = (el) => !!el && el.checkVisibility() && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0
  return {
    recommendation: top(heading('推奨')), conclusion: top(heading('結論')), choices: top(fieldset), other: top(row),
    labelShown: shown(label), fieldShown: shown(field), placeholder: field?.getAttribute('placeholder') ?? null,
  }
}

async function checkQuestions(page, width) {
  const q1 = await page.evaluate(measure, '保存先')
  check(q1 && q1.choices > q1.recommendation && q1.choices > q1.conclusion, `${width}: 1 つだけの質問で、選択肢が推奨・結論より下`, q1)
  check(q1 && q1.other > q1.choices, `${width}: 1 つだけの質問で、「その他」の行が選択肢の最後`)
  check(q1 && q1.labelShown && q1.fieldShown, `${width}: 1 つだけの質問で、「その他」の文字と入力欄が見える`)
  check(q1?.placeholder === '選択肢に無い回答を入力', `${width}: 入力欄の薄い字`, q1?.placeholder)
  const q2 = await page.evaluate(measure, '対応する形式')
  check(q2 && q2.choices > q2.recommendation, `${width}: 複数可の質問で、選択肢が推奨より下`, q2)
  check(q2 && q2.labelShown && q2.fieldShown, `${width}: 複数可の質問で、「その他」の文字と入力欄が見える`)
  // 取り下げた質問は閉じて出るので、開いてから見る
  await page.getByRole('button', { name: 'Q-03 旧方式の扱い' }).click()
  await waitFrames(page, 2)
  const q3 = await page.evaluate(measure, '旧方式の扱い')
  check(q3 && q3.choices === null && q3.other === null, `${width}: 取り下げた質問には選択肢も「その他」の行も無い`, q3)
  // 取り下げた質問を閉じ直して、撮る画面を開いたときの形に戻す
  await page.getByRole('button', { name: 'Q-03 旧方式の扱い' }).click()
}

const pageErrors = (errors) => errors.filter((e) => !e.startsWith('Failed to load resource'))

/** 送信の帯の、質問の数とボタンが欠けずに見えているか (ページの中で動く) */
function measureBar() {
  const bar = document.querySelector('[role="group"][aria-label="回答の送信"]')
  const counts = bar?.querySelector('[aria-live="polite"]')
  const button = [...(bar?.querySelectorAll('button') ?? [])].find((b) => b.textContent.includes('回答を送信'))
  // 画面の中に全部が入っていて、中身がはみ出さず、四辺の真ん中と中央で一番上に見えているのがその物か (角は丸いので見ない)
  const whole = (el) => {
    if (!el) return null
    const box = el.getBoundingClientRect()
    const [x, y] = [(box.left + box.right) / 2, (box.top + box.bottom) / 2]
    const points = [[x, y], [box.left + 2, y], [box.right - 2, y], [x, box.top + 2], [x, box.bottom - 2]]
    const onTop = points.every((at) => { const hit = document.elementFromPoint(...at); return hit === el || el.contains(hit) })
    const inside = box.top >= 0 && box.bottom <= window.innerHeight && box.left >= 0 && box.right <= window.innerWidth
    return { top: Math.round(box.top), bottom: Math.round(box.bottom), ok: box.height > 0 && inside && onTop && el.scrollWidth <= el.clientWidth + 1 }
  }
  return { height: window.innerHeight, text: counts?.textContent, counts: whole(counts), button: whole(button) }
}

/** 横にはみ出している質問・一覧・送信の帯 (ページの中で動く)。文書の幅も見る */
function measureOverflow() {
  const width = document.documentElement.clientWidth
  const parts = [...document.querySelectorAll('article, article fieldset, article textarea, main li, [role="group"][aria-label="回答の送信"]')]
  const over = parts.filter((el) => { const box = el.getBoundingClientRect(); return box.width > 0 && (box.left < 0 || box.right > width + 0.5) })
  return { parts: parts.length, over: over.map((el) => el.tagName), page: document.documentElement.scrollWidth - width }
}

async function checkOverflow(page, label) {
  const found = await page.evaluate(measureOverflow)
  check(found.parts > 0 && found.over.length === 0 && found.page <= 0, `${label}: 質問・一覧・送信の帯が横にはみ出さない`, found)
}

/** 本文のいちばん上・途中・いちばん下で、送信の帯が欠けていないことを確かめる */
async function checkBar(page, label) {
  for (const [name, ratio] of [['上', 0], ['途中', 0.5], ['下', 1]]) {
    const moved = await page.evaluate((at) => {
      let box = document.querySelector('[role="group"][aria-label="回答の送信"]')
      while (box && !(box.scrollHeight > box.clientHeight && getComputedStyle(box).overflowY === 'auto')) box = box.parentElement
      if (!box) return null
      box.scrollTop = (box.scrollHeight - box.clientHeight) * at
      return { scrollTop: Math.round(box.scrollTop), max: box.scrollHeight - box.clientHeight }
    }, ratio)
    await waitFrames(page, 3)
    const bar = await page.evaluate(measureBar)
    check(moved && moved.max > 0 && bar.counts?.ok && bar.button?.ok && /未回答 \d+・回答済 \d+・確定 \d+・取り下げ \d+/.test(bar.text ?? ''),
      `${label}: 本文の${name}で、送信の帯の数とボタンが欠けない`, { ...moved, ...bar })
  }
}

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64')
const DRAFT = '書きかけの相談'

async function run(base, width, id, device) {
  console.log(`--- ${width} (${device.viewport.width}x${device.viewport.height}、${device.hasTouch ? '指' : 'マウス'})`)
  const api = createApi()
  const { page, errors, close } = await openMobile(`${base}/chat/${SESSION}`, { routes: { '**/api/**': api.handle }, device })
  const press = (target) => (device.hasTouch ? target.tap() : target.click())
  const shot = async (name) => {
    const file = path.join(OUT, `qa-page-${id}-${name}.png`)
    await page.screenshot({ path: file })
    console.log(`画像: ${file}`)
  }
  const panel = () => page.getByRole('complementary', { name: 'QA' }).count()
  const draft = async () => ({
    text: await page.getByRole('textbox', { name: 'メッセージ' }).inputValue(), images: await page.getByRole('button', { name: '画像を削除' }).count(),
  })
  try {
    // 会話の画面: 文と画像を書きかけにして、「QA」のボタンを押す
    const button = page.getByRole('link', { name: 'QA を開く(未回答 1)' })
    await button.waitFor({ timeout: 15000 })
    await page.getByRole('textbox', { name: 'メッセージ' }).fill(DRAFT)
    await page.locator('input[type="file"]').first().setInputFiles({ name: 'memo.png', mimeType: 'image/png', buffer: PNG })
    await page.getByRole('button', { name: '画像を削除' }).waitFor()
    check(await panel() === 0, `${width}: 会話の横にパネルが無い`)
    await shot('chat')
    await press(button)
    await page.getByRole('heading', { name: 'demo の QA' }).waitFor({ timeout: 15000 })
    await page.getByRole('heading', { name: 'Q-01 保存先' }).waitFor({ timeout: 15000 })
    const at = new URL(page.url())
    check(at.pathname + at.search === `/projects/${PROJECT}/qa/demo?agent=${OWNER}`, `${width}: ボタンで、担当の会話の QA に答える画面へ移る`, at.pathname + at.search)
    check(await panel() === 0, `${width}: 移った先にも、横のパネルが出ない`)

    // 「戻る」で会話に戻ると、書きかけが残っている
    await page.goBack()
    await button.waitFor()
    const kept = await draft()
    check(kept.text === DRAFT && kept.images === 1, `${width}: 「戻る」で戻ると、書きかけの文と画像が残っている`, kept)
    await shot('back')
    await press(button)
    await page.getByRole('heading', { name: 'Q-01 保存先' }).waitFor()
    await waitFrames(page, 3)
    await checkQuestions(page, width)
    await checkOverflow(page, width)
    await shot('page')

    // 開いている間に質問が足されると、操作しなくても出る
    api.record.questions.push(addedQuestion)
    await page.getByRole('heading', { name: 'Q-04 足された質問' }).waitFor({ timeout: 10000 }).catch(() => {})
    check(await page.getByRole('heading', { name: 'Q-04 足された質問' }).count() === 1, `${width}: 開いている間に足された質問が、操作なしで出る`)

    // 送信の帯は、スクロールしても、キーボードの分だけ高さが縮んでも欠けない
    await checkBar(page, width)
    if (device.isMobile) {
      await page.setViewportSize({ width: device.viewport.width, height: 480 })
      await waitFrames(page, 5)
      await checkBar(page, `${width} (高さ 480)`)
      await shot('short')
      await page.setViewportSize(device.viewport)
      await waitFrames(page, 5)
    }

    // 答えて送ると、担当の会話へ送られ、画面は移らない
    const formats = page.getByRole('article', { name: 'Q-02 対応する形式' })
    await press(formats.getByRole('checkbox', { name: /^A/ }))
    await formats.getByText('保存しました').waitFor({ timeout: 10000 })
    check(api.saves.length === 1 && api.saves[0].id === 'Q-02' && api.saves[0].selected.join() === 'A', `${width}: 選ぶと、その回答が保存される`, api.saves)
    await press(page.getByRole('button', { name: '回答を送信' }))
    const done = page.getByText(/^送信しました/)
    await done.waitFor({ timeout: 10000 })
    check((await done.textContent()).includes('担当の会話'), `${width}: 「送信しました」と送り先が出る`, await done.textContent())
    check(api.sent.length === 1 && api.sent[0].to === OWNER && api.sent[0].message.includes('- 回答: Q-01, Q-02'),
      `${width}: 担当の会話へ、答えた質問の番号を送る`, api.sent.map(({ to, message }) => ({ to, message })))
    check(new URL(page.url()).pathname === `/projects/${PROJECT}/qa/demo`, `${width}: 送っても画面は移らない`)
    // 質問の「その他」の行が見える所まで動かして撮る
    await formats.locator('[data-testid="qa-other-row"]').scrollIntoViewIfNeeded()
    await waitFrames(page, 2)
    await shot('sent')
    // スペックの画面の「QA」も、同じ幅で横にはみ出さない
    await page.goto(`${base}/projects/${PROJECT}/specs/demo/qa?agent=${OWNER}`)
    await page.getByRole('heading', { name: 'Q-01 保存先' }).waitFor({ timeout: 15000 })
    await checkOverflow(page, `${width} (スペックの画面)`)
    await shot('spec')
    check(pageErrors(errors).length === 0, `${width}: ページのエラーが無い`, pageErrors(errors))
  } finally {
    await close()
  }
}

async function main() {
  const server = await serveStatic(path.join(__dirname, '../../../../.host/app/frontend/dist'))
  try {
    await run(server.url, 'PC', 'pc', PC)
    await run(server.url, 'スマホ', 'mobile', MOBILE)
  } finally {
    await server.close()
  }
  check(unknownApi.size === 0, '偽っていない口 (404 を返した) が無い', [...unknownApi])
  if (failures.length) {
    console.log(`NG が ${failures.length} 件あります`)
    process.exit(1)
  }
  console.log('全部 OK')
}

main().catch((error) => {
  console.error(error)
  process.exit(1)
})
