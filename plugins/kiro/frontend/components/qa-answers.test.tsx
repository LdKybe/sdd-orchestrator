import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect, useState } from 'react'
import { afterEach, beforeEach, expect, it, type MockInstance, vi } from 'vitest'

import { QaBody, QaSendBar } from './qa-answers'
import type { QaBroken, QaChoice, QaQuestion, QaRecord } from '../api'
import { projectQaSource } from '../lib/qa'
import { useQaAnswers } from '../lib/qa-answers'
import { waitForPass } from '../test/waits'
import { scrolledIntoView, watchScroll, installMedia } from '@/test/browser'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

/** スペックの QA の記録の口。この試験では、おもにスペック demo の記録を開く */
const recordUrl = (spec: string) => `/api/plugins/kiro/projects/proj/specs/${spec}/qa`
const qaUrl = recordUrl('demo')

/** 質問のファイル 1 つ。text は「質問」の項目。ほかの文章の項目は、渡さなければ空にする */
const question = (id: string, title: string, status: QaQuestion['status'], text: string, answer = '',
  extra: Partial<QaQuestion> = {}): QaQuestion => ({
  kind: 'question', id, title, status, select: null, background: '', question: text, why: '', choices: [],
  recommendation: '', answer, conclusion: '', history: [], rev: `rev-${id}`, ...extra,
})
const doc: QaRecord = {
  path: '.kiro/specs/demo/qa',
  interview: {
    purpose: '冒頭の説明',
    how_to_answer: '- 選択肢を選んで「回答を送信」を押す',
    findings: ['調べた事柄 1', '調べた事柄 2'],
    assumptions: ['前提の事柄'],
  },
  interview_problems: [],
  questions: [
    question('Q-01', '保存先', '未回答', '保存先はどこにしますか'),
    question('Q-02', '認証', '回答済', '認証は要りますか', '要らない'),
    question('Q-03', '画面', '回答済(変更)', '画面の幅は', '狭い幅も'),
    question('Q-04', '言語', '確定', '言語は', '日本語'),
    question('Q-05', '旧案', '取り下げ', '旧案について', '古い回答',
      { history: [{ date: '2026-12-01', note: '前提が変わったため取り下げ' }] }),
  ],
}

// 要求の中身で答えを変える偽のサーバー (入力が消える不具合の再現) のために、handler には要求の init も渡す
const handlers = new Map<string, (init?: RouteInit) => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler(init)
})
/**
 * この試験の中で画面が fetch に渡した要求 (渡した順)。fetch は差し替えず素通しで見る (答えは MSW が返す)。
 * MSW の記録は通信が届いた時に付くので、前の試験で部品が外れるときに出した保存が、次の試験の記録に遅れて入ることがある
 */
const calls = (url: string) => fetchSpy.mock.calls.filter(([path]) => path === url) as Array<[string, RequestInit | undefined]>
const json = (url: string, data: unknown) => handlers.set(url, () => Response.json(data))

type AnswersProps = {
  spec: string
  working: boolean
  onSend: (text: string) => Promise<boolean>
  sendDisabledReason?: string
  /** 足元の、送り先などの表示 */
  target?: string
}
/** 共通の部品を、スペックの画面と同じように組み合わせる (枠は持たない) */
function Answers({ spec, working, onSend, sendDisabledReason, target }: AnswersProps) {
  const state = useQaAnswers({ source: projectQaSource('proj', spec), working, onSend, sendDisabledReason })
  return <>
    <QaBody state={state} />
    <QaSendBar state={state}>{target && <p>{target}</p>}</QaSendBar>
  </>
}

type Props = Partial<AnswersProps>
function props(overrides: Props = {}) {
  return {
    spec: 'demo', working: false,
    onSend: vi.fn(async () => true),
    ...overrides,
  }
}
async function show(overrides: Props = {}) {
  const all = props(overrides)
  let result!: ReturnType<typeof render>
  await act(async () => { result = render(<Answers {...all} />) })
  return { ...result, props: all }
}
/** 作業の終わりの合図で、QA の記録を取り直させる */
async function reread({ rerender, props: given }: Awaited<ReturnType<typeof show>>) {
  for (const working of [true, false]) await act(async () => { rerender(<Answers {...given} working={working} />) })
}
const card = (title: string) => screen.getByRole('article', { name: title })
/** 質問の見出しのボタン (開閉) */
const toggle = (title: string) => within(card(title)).getByRole('button', { name: title })
/** 閉じた質問 (確定・取り下げ) を見出しで開く */
const openCard = (title: string) => act(() => { fireEvent.click(toggle(title)) })
/** 「インタビューについて」の見出しのボタン */
const about = () => screen.getByRole('button', { name: 'インタビューについて' })
const queryAbout = () => screen.queryByRole('button', { name: 'インタビューについて' })
/** 「インタビューについて」を押して開け閉めする */
const toggleAbout = () => act(() => { fireEvent.click(about()) })

let fetchSpy: MockInstance<typeof fetch>
beforeEach(() => {
  fetchSpy = vi.spyOn(globalThis, 'fetch')
  server.use(fetchRoutes(fetchMock))
  json(qaUrl, doc)
})
afterEach(async () => {
  cleanup()
  // 部品が外れるときの保存 (keepalive) は MSW を通って少し後に届く。画面が出した要求がすべてこの試験の答えに
  // 届いてから片付け、次の試験に、答えの無くなった保存の失敗 (警告) を持ち込まない
  await waitForPass(() => expect(fetchMock.mock.calls.length).toBe(fetchSpy.mock.calls.length))
  handlers.clear()
  fetchMock.mockClear()
  fetchSpy.mockRestore()
  vi.useRealTimers()
})

it('面談の目的・答え方・調べて分かったこと・前提と、すべての質問を状況の印付きで出す', async () => {
  await show()
  expect(calls(qaUrl)).toHaveLength(1)
  await toggleAbout()
  // 面談のファイルの項目は、旧い QA ファイルの節と同じ見出しで、質問より前に出す
  const headings = ['目的', '回答方法', '調べて分かったこと', '前提として進めること']
    .map(name => screen.getByRole('heading', { name, level: 3 }))
  const order = [
    headings[0], screen.getByText('冒頭の説明'),
    headings[1], screen.getByText('選択肢を選んで「回答を送信」を押す'),
    headings[2], screen.getByText('調べた事柄 1'), screen.getByText('調べた事柄 2'),
    headings[3], screen.getByText('前提の事柄'),
    card('Q-01 保存先'),
  ]
  for (let i = 1; i < order.length; i += 1) {
    expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  }
  expect(screen.getByText('調べた事柄 1').tagName).toBe('LI')
  expect(screen.getByText('前提の事柄').tagName).toBe('LI')
  const expected = [
    ['Q-01 保存先', '未回答'], ['Q-02 認証', '回答済'], ['Q-03 画面', '回答済(変更)'],
    ['Q-04 言語', '確定'], ['Q-05 旧案', '取り下げ'],
  ]
  for (const [title, status] of expected) {
    const item = card(title)
    expect(within(item).getByRole('heading', { name: title })).toBeInTheDocument()
    expect(within(item).getByText(status, { selector: '[data-status]' })).toBeInTheDocument()
  }
  // 番号の順に並べる
  expect(screen.getAllByRole('article').map(item => within(item).getAllByRole('heading')[0].textContent))
    .toEqual(expected.map(([title]) => title))
  // 状況ごとに見た目も変える (色だけに頼らず、文字と形の両方で見分けられるようにする)
  const styles = expected.map(([title]) => within(card(title)).getByText(/./, { selector: '[data-status]' }).dataset.status)
  expect(new Set(styles).size).toBe(5)
  expect(within(card('Q-01 保存先')).getByText('保存先はどこにしますか')).toBeInTheDocument()
  expect(within(card('Q-05 旧案')).getByText(/前提が変わったため取り下げ/)).toBeInTheDocument()
  // 取り下げ以外は回答欄を出し、保存済みの回答を初期値にする
  expect(within(card('Q-02 認証')).getByRole('textbox', { name: 'Q-02 の回答' })).toHaveValue('要らない')
  expect(within(card('Q-01 保存先')).getByRole('textbox', { name: 'Q-01 の回答' })).toHaveValue('')
  await openCard('Q-04 言語')
  expect(screen.getAllByRole('textbox')).toHaveLength(4)
  // 面談のファイルが読めているときは、誤りの知らせを出さない
  expect(screen.queryByText('インタビューのファイルを読み込めませんでした')).toBeNull()
})

it('調べて分かったことと前提が無ければ、その見出しごと出さない', async () => {
  json(qaUrl, { ...doc, interview: { purpose: '目的の文', how_to_answer: '答え方の文', findings: [], assumptions: [] } })
  await show()
  await toggleAbout()
  expect(screen.getByRole('heading', { name: '目的', level: 3 })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: '回答方法', level: 3 })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: '調べて分かったこと' })).toBeNull()
  expect(screen.queryByRole('heading', { name: '前提として進めること' })).toBeNull()
})

it('面談のファイルが読めないときは、誤りを知らせとして出し、質問は通常どおり出して答えられる', async () => {
  fakeTimers()
  json(qaUrl, {
    ...doc,
    interview: null,
    interview_problems: [
      { file: 'interview.yaml', field: 'purpose', message: '必要な項目がありません', severity: 'error' },
      { file: 'interview.yaml', field: '', message: 'YAML として読み込めません(3 行目)', severity: 'error' },
    ],
  })
  await show()
  const notice = screen.getByRole('region', { name: 'インタビューのファイルを読み込めませんでした' })
  expect(within(notice).getByText('interview.yaml: purpose: 必要な項目がありません')).toBeInTheDocument()
  expect(within(notice).getByText('interview.yaml: YAML として読み込めません(3 行目)')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: '目的' })).toBeNull()
  expect(screen.getAllByRole('article')).toHaveLength(5)
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await wait(800)
  expect(puts('Q-01')).toHaveLength(1)
})

/** 読めない質問のファイル。問題は 2 つ */
const brokenQ02: QaBroken = {
  kind: 'broken', id: 'Q-02', file: 'Q-02.yaml',
  problems: [
    { file: 'Q-02.yaml', field: 'status', message: '状況は 未回答・回答済 などのどれかにしてください', severity: 'error' },
    { file: 'Q-02.yaml', field: 'choices[1].id', message: '記号が重なっています', severity: 'error' },
  ],
  text: 'id: Q-02\nstatus: 保留中\nchoices:\n  - id: A\n    text: とても長い行のある選択肢の内容。横にスクロールして読めるようにする。とても長い行のある選択肢の内容。\n<script>window.hacked = true</script>\n',
}

it('読めない質問は、その番号の場所に誤りの一覧とファイルの中身を出し、回答欄を出さない。ほかの質問は答えられる', async () => {
  fakeTimers()
  json(qaUrl, { ...doc, questions: [doc.questions[0], brokenQ02, doc.questions[2]] })
  const { container } = await show()
  const articles = screen.getAllByRole('article')
  expect(articles).toHaveLength(3)
  const broken = articles[1]
  expect(broken).toBe(card('Q-02'))
  expect(within(broken).getByText('読み込めません')).toBeInTheDocument()
  expect(within(broken).getByText('Q-02.yaml: status: 状況は 未回答・回答済 などのどれかにしてください')).toBeInTheDocument()
  expect(within(broken).getByText('Q-02.yaml: choices[1].id: 記号が重なっています')).toBeInTheDocument()
  // ファイルの中身はそのまま、等幅で、横にスクロールする枠に出す (文字として。要素にはしない)
  const text = within(broken).getByText(/status: 保留中/)
  expect(text.tagName).toBe('PRE')
  expect(text.textContent).toBe(brokenQ02.text)
  expect(text).toHaveClass('font-mono', 'overflow-x-auto', 'whitespace-pre')
  expect(container.querySelector('script')).toBeNull()
  expect(within(broken).queryByRole('textbox')).toBeNull()
  expect(within(broken).queryByRole('checkbox')).toBeNull()
  expect(within(broken).queryByRole('status')).toBeNull()
  // ほかの質問は通常どおり答えられる
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await wait(800)
  expect(puts('Q-01')).toHaveLength(1)
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
  expect(within(card('Q-03 画面')).getByRole('textbox', { name: 'Q-03 の回答' })).toHaveValue('狭い幅も')
})

it('読めなかったときは、その旨を出す', async () => {
  handlers.set(qaUrl, () => Response.json({ detail: 'not found' }, { status: 404 }))
  await show()
  expect(screen.getByText('QA の記録を読み込めませんでした')).toBeInTheDocument()
  expect(screen.queryByRole('article')).toBeNull()
})

/** 一覧と開閉 (qa-list-view) */
const list = () => screen.getByRole('navigation', { name: '質問の一覧' })
const queryList = () => screen.queryByRole('navigation', { name: '質問の一覧' })
const before = (a: Element, b: Element) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)

it('一覧を、面談の説明と質問より前に、質問と同じ番号順で出す', async () => {
  await show()
  await toggleAbout()
  expect(before(list(), screen.getByRole('heading', { name: '目的', level: 3 }))).toBe(true)
  expect(before(list(), card('Q-01 保存先'))).toBe(true)
  // 一覧の行は、サーバーが番号順に並べた質問の並びのまま (一覧も本文も並べ替えない)
  const rows = within(list()).getAllByRole('listitem').map(item => within(item).getByText(/^Q-\d+$/).textContent)
  expect(rows).toEqual(['Q-01', 'Q-02', 'Q-03', 'Q-04', 'Q-05'])
  expect(screen.getAllByRole('article').map(item => within(item).getAllByRole('heading')[0].textContent))
    .toEqual(['Q-01 保存先', 'Q-02 認証', 'Q-03 画面', 'Q-04 言語', 'Q-05 旧案'])
  // 一覧の上の数は、送信の帯と同じ数え方
  expect(within(list()).getByText('未回答 1')).toBeInTheDocument()
})

it('確定・取り下げの質問は閉じ、未回答・回答済・回答済(変更) は開いて出す', async () => {
  await show()
  for (const title of ['Q-01 保存先', 'Q-02 認証', 'Q-03 画面']) {
    expect(toggle(title)).toHaveAttribute('aria-expanded', 'true')
  }
  for (const title of ['Q-04 言語', 'Q-05 旧案']) {
    expect(toggle(title)).toHaveAttribute('aria-expanded', 'false')
  }
  // 閉じた質問の本体は見えない (外さずに隠すだけ)
  expect(within(card('Q-04 言語')).queryByRole('textbox')).toBeNull()
  expect(within(card('Q-04 言語')).getByText('言語は')).not.toBeVisible()
  expect(within(card('Q-02 認証')).getByRole('textbox', { name: 'Q-02 の回答' })).toBeVisible()
})

it('見出しを押すと開閉が変わり、ほかの質問の開閉は変わらない', async () => {
  await show()
  await act(async () => { fireEvent.click(toggle('Q-04 言語')) })
  expect(toggle('Q-04 言語')).toHaveAttribute('aria-expanded', 'true')
  expect(within(card('Q-04 言語')).getByRole('textbox', { name: 'Q-04 の回答' })).toHaveValue('日本語')
  await act(async () => { fireEvent.click(toggle('Q-01 保存先')) })
  expect(toggle('Q-01 保存先')).toHaveAttribute('aria-expanded', 'false')
  expect(within(card('Q-01 保存先')).queryByRole('textbox')).toBeNull()
  await act(async () => { fireEvent.click(toggle('Q-04 言語')) })
  expect(toggle('Q-04 言語')).toHaveAttribute('aria-expanded', 'false')
  expect(toggle('Q-02 認証')).toHaveAttribute('aria-expanded', 'true')
  expect(toggle('Q-05 旧案')).toHaveAttribute('aria-expanded', 'false')
})

it('読めない質問は、開閉の操作を持たず、いつも中身を見せる。一覧にもその番号の場所に出す', async () => {
  json(qaUrl, { ...doc, questions: [doc.questions[0], brokenQ02, doc.questions[3]] })
  await show()
  const broken = card('Q-02')
  expect(within(broken).queryByRole('button')).toBeNull()
  expect(within(broken).getByText(/status: 保留中/)).toBeVisible()
  const rows = within(list()).getAllByRole('listitem')
  expect(rows).toHaveLength(3)
  expect(within(rows[1]).getByText('Q-02')).toBeInTheDocument()
  expect(within(rows[1]).getByText('読み込めません')).toBeInTheDocument()
})

it('読み込み中と読み込みの失敗では、知らせだけを出し、一覧を出さない', async () => {
  let finish!: (response: Response) => void
  handlers.set(qaUrl, () => new Promise<Response>((resolve) => { finish = resolve }))
  await show()
  expect(screen.getByText('読み込んでいます…')).toBeInTheDocument()
  expect(queryList()).toBeNull()
  await act(async () => { finish(Response.json({ detail: 'not found' }, { status: 404 })) })
  expect(screen.getByText('QA の記録を読み込めませんでした')).toBeInTheDocument()
  expect(queryList()).toBeNull()
  expect(screen.queryByRole('article')).toBeNull()
})

it('閉じた質問に保存できていない入力があると、一覧の行と見出しに印を出す', async () => {
  fakeTimers()
  await show()
  await act(async () => { fireEvent.click(toggle('Q-04 言語')) })
  await type('Q-04', '英語')
  await act(async () => { fireEvent.click(toggle('Q-04 言語')) })
  expect(card('Q-04 言語').querySelector('[data-unsaved="waiting"]')).not.toBeNull()
  expect(within(list()).getByRole('button', { name: /Q-04/ }).querySelector('[data-unsaved="waiting"]')).not.toBeNull()
})

it('取り直すと、新しい内容を出す', async () => {
  const view = await show()
  expect(calls(qaUrl)).toHaveLength(1)
  json(qaUrl, { ...doc, questions: [question('Q-06', '新しい質問', '未回答', '追加した')] })
  await reread(view)
  expect(calls(qaUrl)).toHaveLength(2)
  expect(card('Q-06 新しい質問')).toBeInTheDocument()
  expect(screen.queryByRole('article', { name: 'Q-01 保存先' })).toBeNull()
})

it('取り直しの間も、前の内容を出したままにする', async () => {
  const view = await show()
  let finish!: (response: Response) => void
  handlers.set(qaUrl, () => new Promise<Response>((resolve) => { finish = resolve }))
  await reread(view)
  expect(card('Q-01 保存先')).toBeInTheDocument()
  await act(async () => { finish(Response.json({ ...doc, questions: [] })) })
  expect(screen.queryByRole('article')).toBeNull()
})

it('作業中から作業の終わった状態になると取り直す', async () => {
  const view = await show({ working: true })
  expect(calls(qaUrl)).toHaveLength(1)
  json(qaUrl, { ...doc, questions: [question('Q-01', '保存先', '確定', '保存先はどこにしますか', 'S3')] })
  await act(async () => { view.rerender(<Answers {...view.props} working={false} />) })
  expect(calls(qaUrl)).toHaveLength(2)
  expect(within(card('Q-01 保存先')).getByText('確定', { selector: '[data-status]' })).toBeInTheDocument()
  // 作業が始まっただけでは取り直さない
  await act(async () => { view.rerender(<Answers {...view.props} working={true} />) })
  expect(calls(qaUrl)).toHaveLength(2)
})

it('面談の項目や質問の文章に書かれたスクリプト・埋め込み・生の HTML を要素にしない', async () => {
  const hostile = [
    '<script>window.hacked = true</script>',
    '<iframe src="https://example.com"></iframe>',
    '<img src=x onerror="window.hacked = true">',
    '<b>太字</b>',
  ].join('\n\n')
  json(qaUrl, {
    ...doc,
    interview: { purpose: `冒頭\n\n${hostile}`, how_to_answer: hostile, findings: [hostile], assumptions: [hostile] },
    questions: [question('Q-01', '危険', '未回答', `本文\n\n${hostile}`, '', {
      background: hostile, why: hostile, recommendation: hostile, conclusion: hostile,
      history: [{ date: '2026-12-01', note: hostile }],
    })],
  })
  const { container } = await show()
  expect(screen.getByText('冒頭')).toBeInTheDocument()
  expect(screen.getByText('本文')).toBeInTheDocument()
  for (const tag of ['script', 'iframe', 'img', 'b']) expect(container.querySelector(tag)).toBeNull()
  expect((window as unknown as { hacked?: boolean }).hacked).toBeUndefined()
})

// --- 回答欄と自動保存 ---

const answerUrl = (id: string) => `${qaUrl}/answers/${id}`
/** 画面が fetch に渡した回答の保存 (渡した順)。keepalive は通信に載らない fetch の指定なので、素通しの見張りで読む */
const puts = (id: string) => calls(answerUrl(id))
const sent = (id: string, index = 0) => {
  const init = puts(id)[index][1]
  return { init, body: JSON.parse(String(init?.body)) as unknown }
}
const field = (id: string) => screen.getByRole('textbox', { name: `${id} の回答` })
const type = (id: string, value: string) => act(() => { fireEvent.change(field(id), { target: { value } }) })
const blur = (id: string) => act(() => { fireEvent.blur(field(id)) })
const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const savedAs = (id: string, answer: string, rev: string, status: QaQuestion['status'] = '回答済') =>
  handlers.set(answerUrl(id), () => Response.json({ ...question(id, '保存先', status, '保存先はどこにしますか', answer), rev }))
/** 開いている間の読み直しが返す内容を、書いたあとの質問にそろえる (本物のサーバーは、書いた回答を次の読み込みで返す) */
const written = (item: QaQuestion) =>
  json(qaUrl, { ...doc, questions: doc.questions.map(each => each.id === item.id ? item : each) })
// 入力の止まりを数えるのは setTimeout だけ。応答の本文の読み取りが使うほかの時計は本物のままにする
const fakeTimers = () => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })

it('入力が 800ms 止まると、読んだときの版を添えて 1 回だけ保存し、「保存しました」を出す', async () => {
  fakeTimers()
  await show()
  savedAs('Q-01', 'S3 にする', 'rev-2')
  await type('Q-01', 'S3')
  await wait(400)
  await type('Q-01', 'S3 にする')
  await wait(799)
  expect(puts('Q-01')).toHaveLength(0)
  written(question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3 にする', { rev: 'rev-2' }))
  await wait(1)
  expect(puts('Q-01')).toHaveLength(1)
  const { init, body } = sent('Q-01')
  expect(init?.method).toBe('PUT')
  expect(body).toEqual({ answer: 'S3 にする', selected: null, base_rev: 'rev-Q-01' })
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
  // 返ってきた質問で置き換える (状況の印も新しくなる)
  expect(within(card('Q-01 保存先')).getByText('回答済', { selector: '[data-status]' })).toBeInTheDocument()
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(1)
  // 次の保存は、返ってきた版を添える
  savedAs('Q-01', 'S3 にする。理由も', 'rev-3')
  await type('Q-01', 'S3 にする。理由も')
  await blur('Q-01')
  expect(sent('Q-01', 1).body).toEqual({ answer: 'S3 にする。理由も', selected: null, base_rev: 'rev-2' })
})

it('回答欄から離れると、待たずに保存する', async () => {
  fakeTimers()
  await show()
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await blur('Q-01')
  expect(puts('Q-01')).toHaveLength(1)
  expect(screen.getByText('保存しました')).toBeInTheDocument()
  await wait(1000)
  expect(puts('Q-01')).toHaveLength(1)
})

it('保存済みの回答から変わっていなければ保存しない', async () => {
  fakeTimers()
  await show()
  await blur('Q-02')
  await type('Q-02', '要る')
  await type('Q-02', '要らない')
  await wait(1000)
  await blur('Q-02')
  expect(puts('Q-02')).toHaveLength(0)
})

it('保存中に離れても二重に送らず、保存中に書き足した分は終わってから保存する', async () => {
  fakeTimers()
  await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  await type('Q-01', 'S3')
  await blur('Q-01')
  await blur('Q-01')
  await type('Q-01', 'S3 と GCS')
  await wait(1000)
  expect(puts('Q-01')).toHaveLength(1)
  savedAs('Q-01', 'S3 と GCS', 'rev-3')
  await act(async () => { finish(Response.json({ ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3'), rev: 'rev-2' })) })
  expect(field('Q-01')).toHaveValue('S3 と GCS')
  await wait(800)
  expect(puts('Q-01')).toHaveLength(2)
  expect(sent('Q-01', 1).body).toEqual({ answer: 'S3 と GCS', selected: null, base_rev: 'rev-2' })
  expect(screen.getByText('保存しました')).toBeInTheDocument()
})

it('保存に失敗したら、入力を残して理由と「もう一度保存」を出し、押すと保存し直す', async () => {
  fakeTimers()
  await show()
  handlers.set(answerUrl('Q-01'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  await type('Q-01', 'S3')
  await blur('Q-01')
  const item = card('Q-01 保存先')
  expect(within(item).getByText('保存できませんでした')).toBeInTheDocument()
  expect(within(item).getByText(/書き込めませんでした/)).toBeInTheDocument()
  expect(field('Q-01')).toHaveValue('S3')
  // 失敗したまま時間がたっても、勝手に送り直さない
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(1)
  savedAs('Q-01', 'S3', 'rev-2')
  await act(async () => { fireEvent.click(within(item).getByRole('button', { name: 'もう一度保存' })) })
  expect(puts('Q-01')).toHaveLength(2)
  expect(sent('Q-01', 1).body).toEqual({ answer: 'S3', selected: null, base_rev: 'rev-Q-01' })
  expect(within(item).getByText('保存しました')).toBeInTheDocument()
  expect(within(item).queryByText('保存できませんでした')).toBeNull()
})

const conflictWith = (answer: string) => {
  const current = question('Q-02', '認証', '回答済', '認証は要りますか', answer, { rev: 'rev-file' })
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: 'conflict', current }, { status: 409 }))
  written(current)
}

it('食い違いでは、入力を残したままファイルの側の回答を並べ、「自分の入力で上書き」でファイルの版を添えて保存し直す', async () => {
  fakeTimers()
  await show()
  conflictWith('OAuth にする')
  await type('Q-02', 'パスワードだけ')
  await blur('Q-02')
  const item = card('Q-02 認証')
  expect(field('Q-02')).toHaveValue('パスワードだけ')
  expect(within(item).getByRole('status')).toHaveTextContent('ファイルの内容と競合しています')
  const fileSide = within(item).getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('OAuth にする')).toBeInTheDocument()
  // 選ぶまでは勝手に送り直さない
  await wait(2000)
  expect(puts('Q-02')).toHaveLength(1)
  handlers.set(answerUrl('Q-02'), () =>
    Response.json({ ...question('Q-02', '認証', '回答済', '認証は要りますか', 'パスワードだけ'), rev: 'rev-new' }))
  await act(async () => { fireEvent.click(within(fileSide).getByRole('button', { name: '自分の入力で上書き' })) })
  expect(puts('Q-02')).toHaveLength(2)
  expect(sent('Q-02', 1).body).toEqual({ answer: 'パスワードだけ', selected: null, base_rev: 'rev-file' })
  expect(within(item).queryByRole('group', { name: 'どちらを残しますか' })).toBeNull()
  expect(within(item).getByText('保存しました')).toBeInTheDocument()
})

it('食い違いで「ファイルの内容にする」を選ぶと、回答欄をファイルの側にそろえ、保存し直さない', async () => {
  fakeTimers()
  await show()
  conflictWith('OAuth にする')
  await type('Q-02', 'パスワードだけ')
  await blur('Q-02')
  const item = card('Q-02 認証')
  await act(async () => { fireEvent.click(within(item).getByRole('button', { name: 'ファイルの内容にする' })) })
  expect(field('Q-02')).toHaveValue('OAuth にする')
  expect(within(item).queryByRole('group', { name: 'どちらを残しますか' })).toBeNull()
  await wait(2000)
  await blur('Q-02')
  expect(puts('Q-02')).toHaveLength(1)
  // 次に書いたときは、ファイルの側の版を添える
  handlers.set(answerUrl('Q-02'), () =>
    Response.json({ ...question('Q-02', '認証', '回答済', '認証は要りますか', 'OAuth にする。Google で'), rev: 'rev-3' }))
  await type('Q-02', 'OAuth にする。Google で')
  await blur('Q-02')
  expect(sent('Q-02', 1).body).toEqual({ answer: 'OAuth にする。Google で', selected: null, base_rev: 'rev-file' })
})

// 食い違いのあとに取り直しが入り、ファイルの側がさらに進んだ (回答済 → 確定)。食い違いの表示と選んだ後は、新しい方にそろえる
const conflictedQ02 = { ...question('Q-02', '認証', '回答済', '認証は要りますか', 'OAuth にする'), rev: '2' }
const confirmedQ02 = {
  ...question('Q-02', '認証', '確定', '認証は要りますか', 'OAuth にする。Google で'), conclusion: 'Google の OAuth にする', rev: '3',
}
/** Q-02 を書いて食い違いにしたあと、ファイルの側が確定に進み、取り直しが入るところまで */
async function conflictThenConfirmed() {
  fakeTimers()
  const view = await show()
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: 'conflict', current: conflictedQ02 }, { status: 409 }))
  await type('Q-02', 'パスワードだけ')
  await blur('Q-02')
  json(qaUrl, { ...doc, questions: doc.questions.map(item => item.id === 'Q-02' ? confirmedQ02 : item) })
  await reread(view)
  return view
}

it('食い違いのあとに取り直すと、食い違いの表示はいまのファイルの内容に変わる', async () => {
  await conflictThenConfirmed()
  const item = card('Q-02 認証')
  // 入力は残したまま、選ぶことも残っている
  expect(field('Q-02')).toHaveValue('パスワードだけ')
  const fileSide = within(item).getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('OAuth にする。Google で')).toBeInTheDocument()
  expect(within(fileSide).queryByText('OAuth にする')).toBeNull()
})

it('食い違いのあとに取り直してから「ファイルの内容にする」を選んでも、古い内容に戻さない (確定のまま)', async () => {
  const view = await conflictThenConfirmed()
  const item = card('Q-02 認証')
  await act(async () => { fireEvent.click(within(item).getByRole('button', { name: 'ファイルの内容にする' })) })
  expect(field('Q-02')).toHaveValue('OAuth にする。Google で')
  expect(within(item).getByText('確定', { selector: '[data-status]' })).toBeInTheDocument()
  expect(counts()).toBe('未回答 1・回答済 1・確定 2・取り下げ 1')
  // 次の取り直しで、確定を新しい変化として扱って閉じない
  await reread(view)
  expect(field('Q-02')).toBeVisible()
  expect(counts()).toBe('未回答 1・回答済 1・確定 2・取り下げ 1')
  expect(puts('Q-02')).toHaveLength(1)
})

it('食い違いのあとに取り直してから「自分の入力で上書き」を選ぶと、いまのファイルの版を添えて保存する', async () => {
  await conflictThenConfirmed()
  const item = card('Q-02 認証')
  handlers.set(answerUrl('Q-02'), () =>
    Response.json({ ...question('Q-02', '認証', '回答済(変更)', '認証は要りますか', 'パスワードだけ'), rev: '4' }))
  await act(async () => { fireEvent.click(within(item).getByRole('button', { name: '自分の入力で上書き' })) })
  expect(puts('Q-02')).toHaveLength(2)
  expect(sent('Q-02', 1).body).toEqual({ answer: 'パスワードだけ', selected: null, base_rev: '3' })
})

it('作業中も回答欄を入力でき、「作業中」の知らせを出さない', async () => {
  await show({ working: true })
  for (const box of screen.getAllByRole('textbox')) expect(box).toBeEnabled()
  expect(screen.queryByText('エージェントの作業中です')).toBeNull()
})

it('作業中も、入力が止まれば保存する', async () => {
  fakeTimers()
  await show({ working: true })
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await wait(800)
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').body).toEqual({ answer: 'S3', selected: null, base_rev: 'rev-Q-01' })
  expect(screen.getByText('保存しました')).toBeInTheDocument()
  expect(field('Q-01')).toBeEnabled()
})

it('入力が止まる前に作業が始まっても、作業の終わりを待たずに保存する', async () => {
  fakeTimers()
  const view = await show()
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await act(async () => { view.rerender(<Answers {...view.props} working={true} />) })
  await wait(800)
  expect(puts('Q-01')).toHaveLength(1)
  expect(field('Q-01')).toHaveValue('S3')
})

it('取り直した内容で、保存していない入力を消さず、ほかの質問は新しい内容にする', async () => {
  fakeTimers()
  const view = await show()
  await type('Q-01', '書きかけ')
  json(qaUrl, {
    ...doc,
    questions: [
      { ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'エージェントの案'), rev: 'rev-agent' },
      { ...question('Q-02', '認証', '回答済', '認証は要りますか', 'やっぱり要る'), rev: 'rev-agent-2' },
    ],
  })
  await reread(view)
  expect(field('Q-01')).toHaveValue('書きかけ')
  expect(field('Q-02')).toHaveValue('やっぱり要る')
  // 書きかけは読んだときの版で保存し、ファイルの側が変わっていれば食い違いとして知らせる (黙って上書きしない)
  await wait(800)
  expect(sent('Q-01').body).toEqual({ answer: '書きかけ', selected: null, base_rev: 'rev-Q-01' })
})

it('古い取り直しの結果が、新しい結果のあとに返っても使わない', async () => {
  const view = await show()
  let finishOld!: (response: Response) => void
  handlers.set(qaUrl, () => new Promise<Response>((resolve) => { finishOld = resolve }))
  await reread(view)
  json(qaUrl, { ...doc, questions: [question('Q-07', '新しい', '未回答', '新しい方')] })
  await reread(view)
  expect(card('Q-07 新しい')).toBeInTheDocument()
  await act(async () => { finishOld(Response.json({ ...doc, questions: [question('Q-08', '古い', '未回答', '古い方')] })) })
  expect(card('Q-07 新しい')).toBeInTheDocument()
  expect(screen.queryByRole('article', { name: 'Q-08 古い' })).toBeNull()
})

it('保存していない入力があれば、部品が外れるときに keepalive 付きで保存を試みる', async () => {
  fakeTimers()
  const view = await show()
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await act(async () => { view.unmount() })
  expect(puts('Q-01')).toHaveLength(1)
  const { init, body } = sent('Q-01')
  expect(init?.keepalive).toBe(true)
  expect(body).toEqual({ answer: 'S3', selected: null, base_rev: 'rev-Q-01' })
  // 保存済みの質問は送らない
  expect(puts('Q-02')).toHaveLength(0)
})

it('ページを離れるとき (pagehide) にも、保存していない入力を keepalive 付きで保存する', async () => {
  fakeTimers()
  await show()
  savedAs('Q-01', 'S3', 'rev-2')
  await type('Q-01', 'S3')
  await act(async () => { window.dispatchEvent(new Event('pagehide')) })
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').init?.keepalive).toBe(true)
})

it('離れるときの保存に失敗しても、例外を放置しない', async () => {
  fakeTimers()
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  const view = await show()
  handlers.set(answerUrl('Q-01'), () => Promise.reject(new TypeError('body too large')))
  await type('Q-01', 'S3')
  await act(async () => { view.unmount() })
  expect(puts('Q-01')).toHaveLength(1)
  expect(warn).toHaveBeenCalled()
  warn.mockRestore()
})

const otherUrl = recordUrl('other')
const otherDoc: QaRecord = {
  ...doc, path: '.kiro/specs/other/qa', questions: [question('Q-01', '別の保存先', '回答済', '別のファイルの質問', 'B の回答')],
}
const bodies = (id: string) => puts(id).map(([, init]) => JSON.parse(String(init?.body)) as { answer: string })

it('QA ファイルが変わったら、前のファイルの書きかけは前のファイルへ送り、新しいファイルには持ち込まない', async () => {
  fakeTimers()
  const view = await show()
  savedAs('Q-01', 'A の下書き', 'rev-2')
  json(otherUrl, otherDoc)
  await type('Q-01', 'A の下書き')
  await act(async () => { view.rerender(<Answers {...view.props} spec="other" />) })
  expect(calls(otherUrl)).toHaveLength(1)
  expect(field('Q-01')).toHaveValue('B の回答')
  await wait(2000)
  await blur('Q-01')
  // 前のファイルへの離れるときの保存だけが出る
  expect(bodies('Q-01')).toEqual([{ answer: 'A の下書き', selected: null, base_rev: 'rev-Q-01' }])
  expect(sent('Q-01').init?.keepalive).toBe(true)
})

it('前のファイルへの保存の結果が、ファイルを変えたあとに返っても新しい画面に使わない', async () => {
  fakeTimers()
  const view = await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  json(otherUrl, otherDoc)
  await type('Q-01', 'A の回答')
  await blur('Q-01')
  await act(async () => { view.rerender(<Answers {...view.props} spec="other" />) })
  await act(async () => {
    finish(Response.json({ ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'A の回答'), rev: 'rev-2' }))
  })
  expect(field('Q-01')).toHaveValue('B の回答')
  expect(screen.queryByText('保存しました')).toBeNull()
  expect(card('Q-01 別の保存先')).toBeInTheDocument()
  await wait(2000)
  expect(calls(`${otherUrl}/answers/Q-01`)).toHaveLength(0)
})

it('保存中に書き足した分も、部品が外れるときに keepalive 付きで保存する', async () => {
  fakeTimers()
  const view = await show()
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>(() => {}))
  await type('Q-01', 'S3')
  await blur('Q-01')
  await type('Q-01', 'S3 と GCS')
  await act(async () => { view.unmount() })
  expect(puts('Q-01')).toHaveLength(2)
  expect(sent('Q-01', 1).init?.keepalive).toBe(true)
  expect(sent('Q-01', 1).body).toEqual({ answer: 'S3 と GCS', selected: null, base_rev: 'rev-Q-01' })
})

it('保存中のまま外れても、書き足していなければ同じ回答を送り直さない', async () => {
  fakeTimers()
  const view = await show()
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>(() => {}))
  await type('Q-01', 'S3')
  await blur('Q-01')
  await act(async () => { view.unmount() })
  expect(puts('Q-01')).toHaveLength(1)
})

it('離れるときの保存が失敗したり食い違ったりしたら、質問の番号を記録に残す', async () => {
  fakeTimers()
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  const view = await show()
  handlers.set(answerUrl('Q-01'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  conflictWith('OAuth')
  await type('Q-01', 'S3')
  await type('Q-02', 'パスワード')
  await act(async () => { view.unmount() })
  const logged = warn.mock.calls.map(args => args.map(String).join(' '))
  expect(logged.some(line => line.includes('Q-01'))).toBe(true)
  expect(logged.some(line => line.includes('Q-02'))).toBe(true)
  expect(logged.join('\n')).not.toContain('パスワード')
  warn.mockRestore()
})

// --- 送信ボタンと数 ---

// 送っている間は「送信中…」に変わるので、両方の名前で探す
const sendButton = () => screen.getByRole('button', { name: /^(回答を送信|送信中)/ })
const clickSend = () => act(async () => { fireEvent.click(sendButton()) })
const footer = () => screen.getByRole('group', { name: '回答の送信' })
// 数は区切りごとに要素を分けて描く (狭い幅で語の途中で折り返さないため) ので、まとめた文字で比べる
const counts = () => footer().querySelector('[aria-live="polite"]')?.textContent
// 回答済が 1 つも無い QA (未回答と確定だけ)
const unansweredDoc: QaRecord = {
  ...doc,
  questions: [
    question('Q-01', '保存先', '未回答', '保存先はどこにしますか'),
    question('Q-04', '言語', '確定', '言語は', '日本語'),
  ],
}

it('足元に、未回答・回答済 (変更を含む)・確定・取り下げの数と送信ボタンを出す', async () => {
  await show()
  expect(counts()).toBe('未回答 1・回答済 2・確定 1・取り下げ 1')
  expect(within(footer()).getByRole('button', { name: '回答を送信' })).toBeEnabled()
})

it('送信で、保存し直さずに取り直してから、回答と変更の番号を含む文面で送信の関数を 1 回呼ぶ', async () => {
  const { props: given } = await show()
  expect(calls(qaUrl)).toHaveLength(1)
  await clickSend()
  await waitForPass(() => expect(given.onSend).toHaveBeenCalledTimes(1))
  expect(given.onSend).toHaveBeenCalledWith(
    'QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02\n- 回答を変更: Q-03',
  )
  // 送る前に取り直して、いまの状況で文面を作る
  expect(calls(qaUrl)).toHaveLength(2)
  expect(fetchSpy.mock.calls.some(([, init]) => init?.method === 'PUT')).toBe(false)
})

it('回答済が 1 つも無いときは送信ボタンを押せない', async () => {
  json(qaUrl, unansweredDoc)
  await show()
  expect(sendButton()).toBeDisabled()
  expect(counts()).toBe('未回答 1・回答済 0・確定 1・取り下げ 0')
})

it('作業中も送信ボタンを押せ、回答を送る', async () => {
  const { props: given } = await show({ working: true })
  expect(sendButton()).toBeEnabled()
  await clickSend()
  await waitForPass(() => expect(given.onSend).toHaveBeenCalledTimes(1))
  expect(given.onSend).toHaveBeenCalledWith(
    'QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02\n- 回答を変更: Q-03',
  )
})

it('送っている間は送信ボタンを押せず「送信中」を出し、終わると戻す', async () => {
  let finish!: (ok: boolean) => void
  const onSend = vi.fn(() => new Promise<boolean>((resolve) => { finish = resolve }))
  await show({ onSend })
  await clickSend()
  await waitForPass(() => expect(onSend).toHaveBeenCalledTimes(1))
  expect(sendButton()).toBeDisabled()
  expect(sendButton()).toHaveTextContent('送信中')
  await clickSend()
  expect(onSend).toHaveBeenCalledTimes(1)
  await act(async () => { finish(true) })
  expect(sendButton()).toBeEnabled()
  expect(sendButton()).toHaveTextContent(/^回答を送信$/)
})

it('保存していない入力は、送る前に (keepalive なしで) 保存し、取り直した状況で文面に含める', async () => {
  json(qaUrl, unansweredDoc)
  const { props: given } = await show()
  expect(sendButton()).toBeDisabled()
  // 書きかけの回答も、送る前に保存するので、送信ボタンを押せるようにする
  await type('Q-01', 'S3')
  expect(sendButton()).toBeEnabled()
  const order: string[] = []
  handlers.set(answerUrl('Q-01'), () => {
    order.push('PUT')
    return Response.json({ ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3'), rev: 'rev-2' })
  })
  handlers.set(qaUrl, () => {
    order.push('GET')
    return Response.json({ ...unansweredDoc, questions: [
      { ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3'), rev: 'rev-2' },
      question('Q-04', '言語', '回答済(変更)', '言語は', '英語'),
    ] })
  })
  vi.mocked(given.onSend).mockImplementation(async () => { order.push('send'); return true })
  await clickSend()
  await waitForPass(() => expect(given.onSend).toHaveBeenCalledTimes(1))
  expect(order).toEqual(['PUT', 'GET', 'send'])
  expect(sent('Q-01').body).toEqual({ answer: 'S3', selected: null, base_rev: 'rev-Q-01' })
  expect(sent('Q-01').init?.keepalive).toBeFalsy()
  expect(given.onSend).toHaveBeenCalledWith(
    'QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-01\n- 回答を変更: Q-04',
  )
  expect(counts()).toBe('未回答 0・回答済 2・確定 0・取り下げ 0')
})

it('送る前の保存に失敗したら送らず、保存できなかった質問を示し、入力を残す', async () => {
  const { props: given } = await show()
  handlers.set(answerUrl('Q-01'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  await type('Q-01', 'S3')
  await clickSend()
  await waitForPass(() => expect(within(footer()).getByText('保存できなかった質問があります: Q-01')).toBeInTheDocument())
  expect(given.onSend).not.toHaveBeenCalled()
  expect(within(card('Q-01 保存先')).getByText('保存できませんでした')).toBeInTheDocument()
  expect(field('Q-01')).toHaveValue('S3')
  expect(calls(qaUrl)).toHaveLength(1)
  expect(sendButton()).toBeEnabled()
})

it('送る前の保存が食い違ったら送らず、その質問を示して両方を並べる', async () => {
  const { props: given } = await show()
  conflictWith('OAuth にする')
  await type('Q-02', 'パスワードだけ')
  await clickSend()
  await waitForPass(() => expect(within(footer()).getByText('保存できなかった質問があります: Q-02')).toBeInTheDocument())
  expect(given.onSend).not.toHaveBeenCalled()
  expect(within(card('Q-02 認証')).getByRole('group', { name: 'どちらを残しますか' })).toBeInTheDocument()
  // 選んでもらうまでは、押し直しても送らない
  await clickSend()
  await waitForPass(() => expect(within(footer()).getByText('保存できなかった質問があります: Q-02')).toBeInTheDocument())
  expect(given.onSend).not.toHaveBeenCalled()
  expect(puts('Q-02')).toHaveLength(1)
})

it('送れなかったら「送れませんでした」を出す', async () => {
  await show({ onSend: vi.fn(async () => false) })
  await clickSend()
  await waitForPass(() => expect(within(footer()).getByText('送れませんでした')).toBeInTheDocument())
  expect(sendButton()).toBeEnabled()
})

it('送る前の読み直しに失敗したら送らず、「QA の記録」の呼び名で知らせる', async () => {
  const { props: given } = await show()
  handlers.set(qaUrl, () => Response.json({ detail: 'not found' }, { status: 404 }))
  await clickSend()
  await waitForPass(() => expect(within(footer()).getByText('QA の記録を再読み込みできなかったため、送れませんでした')).toBeInTheDocument())
  expect(given.onSend).not.toHaveBeenCalled()
  expect(sendButton()).toBeEnabled()
})

it('書きかけのまま取り下げになった質問は、送る前に保存しようとせず、ほかの回答を送る', async () => {
  const view = await show()
  await type('Q-01', 'S3')
  await act(async () => { view.rerender(<Answers {...view.props} working={true} />) })
  json(qaUrl, { ...doc, questions: [
    question('Q-01', '保存先', '取り下げ', '保存先はどこにしますか\n\n経緯: 不要になった'),
    question('Q-02', '認証', '回答済', '認証は要りますか', '要らない'),
  ] })
  await act(async () => { view.rerender(<Answers {...view.props} working={false} />) })
  expect(within(card('Q-01 保存先')).queryByRole('textbox')).toBeNull()
  await clickSend()
  await waitForPass(() => expect(view.props.onSend).toHaveBeenCalledTimes(1))
  expect(puts('Q-01')).toHaveLength(0)
  expect(view.props.onSend).toHaveBeenCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02')
})

it('保存中に送信を押すと、その保存が終わるまで待ってから 1 回だけ送る', async () => {
  const { props: given } = await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  await type('Q-01', 'S3')
  await blur('Q-01')
  await clickSend()
  expect(given.onSend).not.toHaveBeenCalled()
  await act(async () => {
    finish(Response.json({ ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3'), rev: 'rev-2' }))
  })
  await waitForPass(() => expect(given.onSend).toHaveBeenCalledTimes(1))
  expect(puts('Q-01')).toHaveLength(1)
})

it('保存中に送信を押し、その保存が失敗したら送らずに質問を示す', async () => {
  const { props: given } = await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  await type('Q-01', 'S3')
  await blur('Q-01')
  await clickSend()
  await act(async () => { finish(Response.json({ detail: '書き込めませんでした' }, { status: 500 })) })
  await waitForPass(() => expect(within(footer()).getByText('保存できなかった質問があります: Q-01')).toBeInTheDocument())
  expect(given.onSend).not.toHaveBeenCalled()
  expect(puts('Q-01')).toHaveLength(1)
})

it('送っている間に QA ファイルが変わっても、新しいファイルには「送信中」を出さない', async () => {
  const onSend = vi.fn(() => new Promise<boolean>(() => {}))
  const view = await show({ onSend })
  json(otherUrl, otherDoc)
  await clickSend()
  await waitForPass(() => expect(onSend).toHaveBeenCalledTimes(1))
  await act(async () => { view.rerender(<Answers {...view.props} spec="other" />) })
  expect(card('Q-01 別の保存先')).toBeInTheDocument()
  expect(sendButton()).toHaveTextContent(/^回答を送信$/)
  expect(sendButton()).toBeEnabled()
})

it('保存中に書き足して送信を押し、その保存が返る前に QA ファイルが変わっても、書き足した分は前のファイルへ保存する', async () => {
  const view = await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  json(otherUrl, otherDoc)
  await type('Q-01', 'S3')
  await blur('Q-01')
  await type('Q-01', 'S3 にする')
  await clickSend()
  savedAs('Q-01', 'S3 にする', 'rev-3')
  await act(async () => { view.rerender(<Answers {...view.props} spec="other" />) })
  await act(async () => {
    finish(Response.json({ ...question('Q-01', '保存先', '回答済', '保存先はどこにしますか', 'S3'), rev: 'rev-2' }))
  })
  // 送信の続きの保存 (keepalive でないもの) は、保存が返った版を添えて前のファイルへ送る
  await waitForPass(() => expect(puts('Q-01').filter(([, init]) => !init?.keepalive)).toHaveLength(2))
  expect(calls(`${otherUrl}/answers/Q-01`)).toHaveLength(0)
  const followUp = puts('Q-01').filter(([, init]) => !init?.keepalive)[1]
  expect(JSON.parse(String(followUp[1]?.body))).toEqual({ answer: 'S3 にする', selected: null, base_rev: 'rev-2' })
})

// --- 置き場所ごとの入力 (送信を押せない理由、足元の表示) ---

it('送信を押せない理由を受け取ると、送信ボタンを押せなくし、足元に理由を出す', async () => {
  const reason = 'この QA の記録を書いた会話が見つからないため、送れません。回答は保存されます。'
  const view = await show({ sendDisabledReason: reason })
  expect(within(footer()).getByText(reason)).toBeInTheDocument()
  expect(sendButton()).toBeDisabled()
  // 理由が無くなれば、今までどおり押せる
  await act(async () => { view.rerender(<Answers {...view.props} sendDisabledReason={undefined} />) })
  expect(within(footer()).queryByText(reason)).toBeNull()
  expect(sendButton()).toBeEnabled()
})

it('足元に、置き場所ごとの表示 (送り先など) を、数と送信ボタンと同じ帯に出す', async () => {
  await show({ target: '送り先: 会話 A' })
  expect(within(footer()).getByText('送り先: 会話 A')).toBeInTheDocument()
  expect(counts()).toBe('未回答 1・回答済 2・確定 1・取り下げ 1')
})

// --- 選択の保存 (版 2) ---

const choice = (id: string, text: string, recommended = false, selected = false): QaChoice =>
  ({ id, text, recommended, selected })
/** choices の選択を、記号の並びどおりに付け直す */
const pick = (item: QaQuestion, selected: string[], extra: Partial<QaQuestion> = {}): QaQuestion =>
  ({ ...item, choices: item.choices.map(c => ({ ...c, selected: selected.includes(c.id) })), ...extra })
const storage = {
  ...question('Q-01', '保存先', '未回答', '保存先はどこにしますか'),
  select: 'single' as const,
  choices: [choice('A', 'S3'), choice('B', 'ローカルのディスク', true), choice('C', 'データベース')],
}
const auth = {
  ...question('Q-02', '認証', '回答済', '認証は要りますか', 'メモ'),
  select: 'multi' as const,
  choices: [choice('A', 'OAuth', true, true), choice('B', 'パスワード'), choice('C', 'なし')],
}
const openEnded = { ...question('Q-03', '気になること', '未回答', 'ほかに気になることは'), choices: [choice('推奨どおり', '', true)] }
const doc2: QaRecord = { ...doc, questions: [storage, auth, openEnded] }
const box = (title: string, id: string) =>
  within(card(title)).getByRole('checkbox', { name: new RegExp(`^${id}(\\s|$)`) })
const check = (title: string, id: string) => act(() => { fireEvent.click(box(title, id)) })
/** 保存の要求に、返す質問を決める */
const replies = (id: string, reply: QaQuestion) => handlers.set(answerUrl(id), () => Response.json(reply))

it('チェックすると入力の止まりを待たずにすぐ保存し、選択の並びと自由入力を送る。自由入力は 800ms 待つ', async () => {
  // 選択と自由入力を併用できるのは複数可だけ (1 つだけでは「その他」に書くと選択が外れる)
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  replies('Q-02', pick(auth, ['A', 'B'], { rev: 'rev-2' }))
  await check('Q-02 認証', 'B')
  await wait(0)
  expect(puts('Q-02')).toHaveLength(1)
  expect(sent('Q-02').body).toEqual({ answer: 'メモ', selected: ['A', 'B'], base_rev: 'rev-Q-02' })
  expect(box('Q-02 認証', 'B')).toBeChecked()
  expect(within(card('Q-02 認証')).getByText('保存しました')).toBeInTheDocument()
  expect(within(card('Q-02 認証')).getByText('回答済', { selector: '[data-status]' })).toBeInTheDocument()
  // 自由入力は今までどおり、止まってから選択と一緒に送る
  replies('Q-02', pick(auth, ['A', 'B'], { answer: '費用を抑えたい', rev: 'rev-3' }))
  await type('Q-02', '費用を抑えたい')
  await wait(799)
  expect(puts('Q-02')).toHaveLength(1)
  await wait(1)
  expect(sent('Q-02', 1).body).toEqual({ answer: '費用を抑えたい', selected: ['A', 'B'], base_rev: 'rev-2' })
})

it('1 つだけの質問の選択は、待たずにすぐ保存する', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  replies('Q-01', pick(storage, ['B'], { status: '回答済', rev: 'rev-2' }))
  await check('Q-01 保存先', 'B')
  await wait(0)
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').body).toEqual({ answer: '', selected: ['B'], base_rev: 'rev-Q-01' })
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
})

it('選択を外して何も選ばない状態も、空の並びとしてすぐ保存する (「変えない」とは送らない)', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  replies('Q-02', pick(auth, [], { rev: 'rev-2' }))
  await check('Q-02 認証', 'A')
  await wait(0)
  expect(sent('Q-02').body).toEqual({ answer: 'メモ', selected: [], base_rev: 'rev-Q-02' })
})

it('選択肢の無い質問の「推奨どおり」も、選択として保存する', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  replies('Q-03', pick(openEnded, ['推奨どおり'], { status: '回答済', rev: 'rev-2' }))
  await check('Q-03 気になること', '推奨どおり')
  await wait(0)
  expect(sent('Q-03').body).toEqual({ answer: '', selected: ['推奨どおり'], base_rev: 'rev-Q-03' })
})

it('保存中に選び直した分は、その保存が終わってから続けてすぐ保存する', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-02'), () => new Promise<Response>((resolve) => { finish = resolve }))
  await check('Q-02 認証', 'B')
  await wait(0)
  expect(puts('Q-02')).toHaveLength(1)
  await check('Q-02 認証', 'C')
  await wait(1000)
  expect(puts('Q-02')).toHaveLength(1)
  expect(box('Q-02 認証', 'C')).toBeChecked()
  replies('Q-02', pick(auth, ['A', 'B', 'C'], { rev: 'rev-3' }))
  await act(async () => { finish(Response.json(pick(auth, ['A', 'B'], { rev: 'rev-2' }))) })
  await wait(0)
  expect(puts('Q-02')).toHaveLength(2)
  expect(sent('Q-02', 1).body).toEqual({ answer: 'メモ', selected: ['A', 'B', 'C'], base_rev: 'rev-2' })
  expect(screen.getByText('保存しました')).toBeInTheDocument()
})

it('保存に失敗したら、選択と入力を画面に残し、「もう一度保存」で両方を送り直す', async () => {
  // 選択と自由入力の両方を書きかけにできるのは複数可 (1 つだけでは選ぶと「その他」が外れる)
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  await type('Q-02', '速さ重視')
  await check('Q-02 認証', 'C')
  await wait(0)
  const item = card('Q-02 認証')
  expect(within(item).getByText('保存できませんでした')).toBeInTheDocument()
  expect(box('Q-02 認証', 'C')).toBeChecked()
  expect(field('Q-02')).toHaveValue('速さ重視')
  // 失敗したまま時間がたっても、勝手に送り直さない
  await wait(2000)
  expect(puts('Q-02')).toHaveLength(1)
  replies('Q-02', pick(auth, ['A', 'C'], { answer: '速さ重視', rev: 'rev-2' }))
  await act(async () => { fireEvent.click(within(item).getByRole('button', { name: 'もう一度保存' })) })
  expect(sent('Q-02', 1).body).toEqual({ answer: '速さ重視', selected: ['A', 'C'], base_rev: 'rev-Q-02' })
  expect(within(item).getByText('保存しました')).toBeInTheDocument()
})

const conflictOn = (item: QaQuestion) => {
  const current = { ...item, rev: 'rev-file' }
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: 'conflict', current }, { status: 409 }))
  json(qaUrl, { ...doc2, questions: doc2.questions.map(each => each.id === current.id ? current : each) })
}

it('食い違いでは、選択と入力を残したまま、ファイルの側の選択と自由入力を並べる。上書きは両方を送る', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  conflictOn(pick(auth, ['C'], { answer: '社内だけ' }))
  await check('Q-02 認証', 'B')
  await wait(0)
  const item = card('Q-02 認証')
  expect(within(item).getByRole('status')).toHaveTextContent('ファイルの内容と競合しています')
  expect(box('Q-02 認証', 'A')).toBeChecked()
  expect(box('Q-02 認証', 'B')).toBeChecked()
  expect(box('Q-02 認証', 'C')).not.toBeChecked()
  expect(field('Q-02')).toHaveValue('メモ')
  const fileSide = within(item).getByRole('group', { name: 'どちらを残しますか' })
  expect(within(fileSide).getByText('選択: C')).toBeInTheDocument()
  expect(within(fileSide).getByText('社内だけ')).toBeInTheDocument()
  // 選ぶまでは勝手に送り直さない
  await wait(2000)
  expect(puts('Q-02')).toHaveLength(1)
  replies('Q-02', pick(auth, ['A', 'B'], { rev: 'rev-new' }))
  await act(async () => { fireEvent.click(within(fileSide).getByRole('button', { name: '自分の入力で上書き' })) })
  expect(sent('Q-02', 1).body).toEqual({ answer: 'メモ', selected: ['A', 'B'], base_rev: 'rev-file' })
  expect(within(item).getByText('保存しました')).toBeInTheDocument()
})

it('食い違いで「ファイルの内容にする」を選ぶと、選択も自由入力もファイルの側にそろえ、保存し直さない', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  conflictOn(pick(auth, ['C'], { answer: '社内だけ' }))
  await check('Q-02 認証', 'B')
  await wait(0)
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'ファイルの内容にする' })) })
  expect(box('Q-02 認証', 'A')).not.toBeChecked()
  expect(box('Q-02 認証', 'B')).not.toBeChecked()
  expect(box('Q-02 認証', 'C')).toBeChecked()
  expect(field('Q-02')).toHaveValue('社内だけ')
  await wait(2000)
  expect(puts('Q-02')).toHaveLength(1)
})

it('食い違いでも、ファイルの側がすでに同じ選択と自由入力なら、保存できたものとして扱う', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  conflictOn(pick(auth, ['A', 'B']))
  await check('Q-02 認証', 'B')
  await wait(0)
  expect(screen.queryByRole('group', { name: 'どちらを残しますか' })).toBeNull()
  expect(screen.getByText('保存しました')).toBeInTheDocument()
})

it('読み直すと、保存済みの選択を表示する', async () => {
  json(qaUrl, doc2)
  const shown = await show()
  expect(box('Q-02 認証', 'A')).toBeChecked()
  expect(box('Q-02 認証', 'B')).not.toBeChecked()
  expect(field('Q-02')).toHaveValue('メモ')
  json(qaUrl, { ...doc2, questions: [storage, pick(auth, ['B', 'C'], { rev: 'rev-other' }), openEnded] })
  await reread(shown)
  expect(box('Q-02 認証', 'A')).not.toBeChecked()
  expect(box('Q-02 認証', 'B')).toBeChecked()
  expect(box('Q-02 認証', 'C')).toBeChecked()
})

it('選んだだけ (自由入力は空) でも書きかけの回答として送信を押せ、送る前に保存して文面に含める', async () => {
  json(qaUrl, { ...doc2, questions: [storage, openEnded] })
  const { props: given } = await show()
  expect(sendButton()).toBeDisabled()
  // 保存が返る前に送信を押せることを確かめるため、保存は止めておく
  let finish!: (response: Response) => void
  handlers.set(answerUrl('Q-01'), () => new Promise<Response>((resolve) => { finish = resolve }))
  await check('Q-01 保存先', 'A')
  expect(sendButton()).toBeEnabled()
  json(qaUrl, { ...doc2, questions: [pick(storage, ['A'], { status: '回答済', rev: 'rev-2' }), openEnded] })
  await clickSend()
  await act(async () => { finish(Response.json(pick(storage, ['A'], { status: '回答済', rev: 'rev-2' }))) })
  await waitForPass(() => expect(given.onSend).toHaveBeenCalledTimes(1))
  expect(sent('Q-01').body).toEqual({ answer: '', selected: ['A'], base_rev: 'rev-Q-01' })
  expect(given.onSend).toHaveBeenCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-01')
})

it('保存していない選択も、部品が外れるときに keepalive 付きで保存する', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  const view = await show()
  replies('Q-01', pick(storage, ['A'], { status: '回答済', rev: 'rev-2' }))
  await check('Q-01 保存先', 'A')
  // すぐ保存するための待ち (0ms) が回る前に外れる
  await act(async () => { view.unmount() })
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').init?.keepalive).toBe(true)
  expect(sent('Q-01').body).toEqual({ answer: '', selected: ['A'], base_rev: 'rev-Q-01' })
})

// --- 「その他」の行 (版 2) ---

/** 幅の判定 (matchMedia) を差し替える。wide なら広い幅 */
const stubWidth = (wide: boolean) => installMedia(() => wide)
const other = (title: string) => within(card(title)).getByRole('checkbox', { name: 'その他' })
const press = (element: HTMLElement) => act(() => { fireEvent.click(element) })
/** 1 つだけの質問だけを置いた版 2 の文書 */
const singleDoc = (item: QaQuestion): QaRecord => ({ ...doc2, questions: [item] })

it('1 つだけ: 広い幅でも、「その他」の印を押しても保存せず、書くと選択なしと文章の組で 1 回だけ保存する', async () => {
  stubWidth(true)
  fakeTimers()
  json(qaUrl, singleDoc(pick(storage, ['B'], { status: '回答済' })))
  await show()
  // 入力欄ははじめから見える。印を押すと入力欄にフォーカスするだけで、選択は変えない
  expect(field('Q-01')).toBeVisible()
  await press(other('Q-01 保存先'))
  expect(box('Q-01 保存先', 'B')).toBeChecked()
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(0)
  const cloud = pick(storage, [], { status: '回答済', answer: 'クラウド', rev: 'rev-2' })
  replies('Q-01', cloud)
  await type('Q-01', 'クラウド')
  await wait(0)
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').body).toEqual({ answer: 'クラウド', selected: [], base_rev: 'rev-Q-01' })
  json(qaUrl, singleDoc(cloud))
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(1)
  expect(box('Q-01 保存先', 'B')).not.toBeChecked()
  expect(other('Q-01 保存先')).toBeChecked()
})

it('1 つだけ: 「その他」に書いてある間にほかの選択肢を選ぶと、「その他」が外れて自由入力を空で保存する', async () => {
  fakeTimers()
  json(qaUrl, singleDoc({ ...storage, status: '回答済', answer: 'クラウド' }))
  await show()
  replies('Q-01', pick(storage, ['A'], { status: '回答済', rev: 'rev-2' }))
  await check('Q-01 保存先', 'A')
  await wait(0)
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').body).toEqual({ answer: '', selected: ['A'], base_rev: 'rev-Q-01' })
  expect(field('Q-01')).toHaveValue('')
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(1)
})

it('1 つだけ: 「その他」から選択肢に移ると自由入力は空になり、入力欄は見えたまま。もう一度書くと選択なしと文章で保存する', async () => {
  stubWidth(true)
  fakeTimers()
  json(qaUrl, singleDoc({ ...storage, status: '回答済', answer: 'クラウド' }))
  await show()
  expect(other('Q-01 保存先')).toBeChecked()
  replies('Q-01', pick(storage, ['A'], { status: '回答済', rev: 'rev-2' }))
  await check('Q-01 保存先', 'A')
  await wait(0)
  expect(sent('Q-01').body).toEqual({ answer: '', selected: ['A'], base_rev: 'rev-Q-01' })
  expect(field('Q-01')).toBeVisible()
  expect(field('Q-01')).toHaveValue('')
  replies('Q-01', pick(storage, [], { status: '回答済', answer: 'オンプレ', rev: 'rev-3' }))
  await type('Q-01', 'オンプレ')
  expect(box('Q-01 保存先', 'A')).not.toBeChecked()
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(2)
  expect(sent('Q-01', 1).body).toEqual({ answer: 'オンプレ', selected: [], base_rev: 'rev-2' })
})

it('複数可: 「その他」の文章と選択肢の選択は互いに外さない', async () => {
  fakeTimers()
  json(qaUrl, doc2)
  await show()
  replies('Q-02', pick(auth, ['A', 'C'], { rev: 'rev-2' }))
  await check('Q-02 認証', 'C')
  await wait(0)
  expect(sent('Q-02').body).toEqual({ answer: 'メモ', selected: ['A', 'C'], base_rev: 'rev-Q-02' })
  expect(field('Q-02')).toHaveValue('メモ')
  replies('Q-02', pick(auth, ['A', 'C'], { answer: 'メモ。追記', rev: 'rev-3' }))
  await type('Q-02', 'メモ。追記')
  await wait(800)
  expect(sent('Q-02', 1).body).toEqual({ answer: 'メモ。追記', selected: ['A', 'C'], base_rev: 'rev-2' })
  expect(box('Q-02 認証', 'A')).toBeChecked()
  expect(box('Q-02 認証', 'C')).toBeChecked()
})

it('1 つだけで選択と自由入力の両方がある回答は、読み込んだだけでは変えず、保存もしない', async () => {
  for (const wide of [true, false]) {
    stubWidth(wide)
    fakeTimers()
    json(qaUrl, singleDoc(pick(storage, ['B'], { status: '回答済', answer: 'B に加えて' })))
    await show()
    expect(box('Q-01 保存先', 'B')).toBeChecked()
    expect(field('Q-01')).toHaveValue('B に加えて')
    expect(within(card('Q-01 保存先')).getByTestId('qa-other-row').dataset.state).toBe('on')
    await wait(2000)
    expect(puts('Q-01')).toHaveLength(0)
    cleanup()
  }
})

it('選択肢の無い質問は「推奨どおり」と「その他」を出し、「その他」に書くと「推奨どおり」を外して保存する', async () => {
  fakeTimers()
  json(qaUrl, { ...doc2, questions: [pick(openEnded, ['推奨どおり'], { status: '回答済' })] })
  await show()
  const item = card('Q-03 気になること')
  expect(box('Q-03 気になること', '推奨どおり')).toBeChecked()
  expect(within(item).getByTestId('qa-other-row')).toContainElement(field('Q-03'))
  expect(within(item).getAllByRole('textbox')).toHaveLength(1)
  replies('Q-03', pick(openEnded, [], { status: '回答済', answer: '性能も見たい', rev: 'rev-2' }))
  await type('Q-03', '性能も見たい')
  await wait(0)
  expect(puts('Q-03')).toHaveLength(1)
  expect(sent('Q-03').body).toEqual({ answer: '性能も見たい', selected: [], base_rev: 'rev-Q-03' })
  expect(box('Q-03 気になること', '推奨どおり')).not.toBeChecked()
})

it('選択肢が 1 つも無い質問は「その他」の行を出さず、下の自由入力だけを出す', async () => {
  await show()
  expect(screen.queryByTestId('qa-other-row')).toBeNull()
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(within(card('Q-01 保存先')).getByRole('textbox', { name: 'Q-01 の回答' })).toBeInTheDocument()
  // 取り下げの質問には何も出さない
  expect(within(card('Q-05 旧案')).queryByRole('textbox')).toBeNull()
})

it('「確定」の質問で「その他」に書くと、選択なしと文章の組を 1 回送り、「回答済(変更)」になる', async () => {
  fakeTimers()
  json(qaUrl, singleDoc(pick(storage, ['B'], { status: '確定' })))
  await show()
  const changed = pick(storage, [], { status: '回答済(変更)', answer: 'やはり C も', rev: 'rev-2' })
  replies('Q-01', changed)
  await openCard('Q-01 保存先')
  json(qaUrl, singleDoc(changed))
  await type('Q-01', 'やはり C も')
  await wait(0)
  expect(puts('Q-01')).toHaveLength(1)
  expect(sent('Q-01').body).toEqual({ answer: 'やはり C も', selected: [], base_rev: 'rev-Q-01' })
  await wait(2000)
  expect(puts('Q-01')).toHaveLength(1)
  expect(within(card('Q-01 保存先')).getByText('回答済(変更)', { selector: '[data-status]' })).toBeInTheDocument()
  expect(box('Q-01 保存先', 'B')).not.toBeChecked()
})

// --- 「回答を送信」で入力が消える不具合の再現 (qa-structured-store 5.1。直すのは 5.5) ---
// 報告 (2026-12-04): エージェントが Q-09 を「未回答」に戻して回答を空にした直後、「その他」の行に入力して
// 「回答を送信」を押すと、入力が消えた。5.1 で旧い型のまま書き、5.3 で新しい型 (構造化した項目、整数の版、
// 面談のフォルダ) に書き直した。backend の読み書きを偽のサーバーで写して試す

/** 「1 つだけ」の質問 Q-09。選択肢の並びの最後に「その他」の行が出る */
const q09Template: QaQuestion = {
  ...question('Q-09', '気がかり', '未回答', 'ほかに気がかりはありますか'),
  select: 'single', choices: [choice('A', '費用'), choice('B', '速さ', true), choice('C', '保守のしやすさ')],
}
const q09Title = 'Q-09 気がかり'
const selectedOf = (item: QaQuestion) => item.choices.filter(c => c.selected).map(c => c.id)
/** backend の版: ファイルの version (整数)。書くたびに増え、同じ内容に戻しても元の版には戻らない */
let q09Version = 0
/** Q-09 を 1 回書いた内容。版は前に書いたものより必ず大きい */
const q09 = (status: QaQuestion['status'], answer: string, selected: string[] = []): QaQuestion => {
  q09Version += 1
  return pick(q09Template, selected, { status, answer, rev: String(q09Version) })
}

type Q09Server = {
  q09: QaQuestion
  /** あれば、保存の要求をこの約束が解けるまで止める (保存中に送信を押す場合)。要求を受けた時点の値を使う */
  hold?: Promise<void>
  /** あれば、読み込みの応答をこの約束が解けるまで遅らせる。中身は要求を受けた時点のもの (遅い取り直し) */
  readGate?: Promise<void>
}
/** backend の QA の読み書きを写した偽のサーバー。Q-02 (回答済) と Q-09 を持ち、版を比べて書く */
function q09Server(initial: QaQuestion): Q09Server {
  const server: Q09Server = { q09: initial }
  handlers.set(qaUrl, async () => {
    const snapshot = { ...doc2, questions: [auth, server.q09] }
    const gate = server.readGate
    if (gate) await gate
    return Response.json(snapshot)
  })
  handlers.set(answerUrl('Q-09'), async (init) => {
    const body = JSON.parse(String(init?.body)) as { answer: string; selected: string[] | null; base_rev: string }
    const hold = server.hold
    if (hold) await hold
    if (body.base_rev !== server.q09.rev) return Response.json({ detail: 'conflict', current: server.q09 }, { status: 409 })
    const { status } = server.q09
    const next = status === '未回答' ? '回答済' : status === '確定' ? '回答済(変更)' : status
    server.q09 = q09(next, body.answer, body.selected ?? selectedOf(server.q09))
    return Response.json(server.q09)
  })
  return server
}

/** 「その他」の行に書く。広い幅で入力欄が出ていなければ、先に「その他」を選ぶ */
async function writeOther(text: string) {
  if (!screen.queryByRole('textbox', { name: 'Q-09 の回答' })) await press(other(q09Title))
  await type('Q-09', text)
}
/** いま画面に出ている Q-09 の自由入力。入力欄が無ければ null */
const q09Text = () => (screen.queryByRole('textbox', { name: 'Q-09 の回答' }) as HTMLTextAreaElement | null)?.value ?? null

/** 描画した部品と、props を変えて描き直す口 */
async function mount(overrides: Props = {}) {
  let current = props(overrides)
  let view!: ReturnType<typeof render>
  await act(async () => { view = render(<Answers {...current} />) })
  const update = async (change: Props) => {
    current = { ...current, ...change }
    await act(async () => { view.rerender(<Answers {...current} />) })
  }
  /** 作業の終わりの合図で、QA の記録を取り直させる */
  const reread = async () => {
    await update({ working: true })
    await update({ working: false })
  }
  return { update, reread, onSend: current.onSend }
}

/**
 * 報告の前段: 利用者が「その他」に最初の回答を書いて保存し、送る。エージェントのターンで Q-09 を「未回答」に戻して回答を空にする
 * (作業の途中に読み直し、ターンの終わりでもう一度取り直す)
 */
async function answerThenAgentResets(
  server: Q09Server, ui: Awaited<ReturnType<typeof mount>>, beforeTurnEnd?: () => void,
) {
  const preAnswerRev = server.q09.rev
  await writeOther('最初の回答')
  await wait(800)
  expect(server.q09.answer).toBe('最初の回答')
  await clickSend()
  await waitForPass(() => expect(ui.onSend).toHaveBeenCalledTimes(1))
  // エージェントの作業
  await ui.update({ working: true })
  server.q09 = q09('未回答', '')
  // 版は整数なので、戻しても回答前の版には戻らない
  expect(server.q09.rev).not.toBe(preAnswerRev)
  // 作業の途中の、2 秒ごとの読み直し
  await wait(2000)
  beforeTurnEnd?.()
  await ui.update({ working: false })
  expect(within(card(q09Title)).getByText('未回答', { selector: '[data-status]' })).toBeInTheDocument()
  expect(q09Text() ?? '').toBe('')
}

/** 送信が終わる (送った、または送れなかった知らせが出る) まで待つ */
async function sendAndSettle(onSend: ReturnType<typeof vi.fn>, sentBefore: number) {
  await clickSend()
  await waitForPass(() => {
    const note = within(footer()).queryByRole('status')
    expect(onSend.mock.calls.length > sentBefore || note !== null).toBe(true)
  })
  await wait(0)
}

// 報告の手順そのもの (取り直しが順に返る場合) は、どの幅・どの間合いでも再現しなかった (入力は保存されて送られ、残る)。
// 再現したのは、下の仮説 1 (遅れて返る取り直し) の間合いだけ
type Timing = 'すぐ送信' | '離れてから送信' | '保存のあとで送信' | '保存中に送信'
const timings: Timing[] = ['すぐ送信', '離れてから送信', '保存のあとで送信', '保存中に送信']

for (const wide of [true, false]) {
  for (const timing of timings) {
    it(`入力が消える不具合の再現 (${wide ? '広い幅' : 'スマホ相当'}・${timing}): 未回答に戻った直後に「その他」へ書いて送っても、入力が残り保存されて送られる`, async () => {
      stubWidth(wide)
      fakeTimers()
      const server = q09Server(q09('未回答', ''))
      const ui = await mount()
      await answerThenAgentResets(server, ui)

      await writeOther('新しい回答')
      let release: (() => void) | undefined
      if (timing === '離れてから送信') await blur('Q-09')
      if (timing === '保存のあとで送信') await wait(800)
      if (timing === '保存中に送信') {
        server.hold = new Promise<void>((resolve) => { release = resolve })
        await wait(800)
        expect(within(card(q09Title)).getByText('保存しています…')).toBeInTheDocument()
      }
      if (release) {
        await clickSend()
        await act(async () => { release?.() })
        server.hold = undefined
        await waitForPass(() => expect(ui.onSend).toHaveBeenCalledTimes(2))
      } else {
        await sendAndSettle(vi.mocked(ui.onSend), 1)
      }

      expect(within(footer()).queryByRole('status')).toBeNull()
      expect(q09Text()).toBe('新しい回答')
      expect(server.q09).toMatchObject({ status: '回答済', answer: '新しい回答' })
      expect(ui.onSend).toHaveBeenLastCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02, Q-09')
      // 送ったあと、ターンが動いて止まっても (取り直しても) 消えない
      await ui.update({ working: true })
      await ui.update({ working: false })
      expect(q09Text()).toBe('新しい回答')
    })
  }
}

it('入力が消える不具合の再現 (取り直しが返る前に書く): 戻される前の画面に書いた入力は、食い違いとして残り、黙って送らない', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  await writeOther('最初の回答')
  await wait(800)
  await clickSend()
  await waitForPass(() => expect(ui.onSend).toHaveBeenCalledTimes(1))
  // エージェントが戻すが、取り直しの応答が遅れ、画面はまだ「最初の回答」を出している
  await ui.update({ working: true })
  server.q09 = q09('未回答', '')
  let releaseRead!: () => void
  server.readGate = new Promise<void>((resolve) => { releaseRead = resolve })
  await ui.update({ working: false })
  server.readGate = undefined
  expect(q09Text()).toBe('最初の回答')
  await writeOther('新しい回答')
  await act(async () => { releaseRead() })
  expect(q09Text()).toBe('新しい回答')
  await sendAndSettle(vi.mocked(ui.onSend), 1)
  // 書いたときの版 (最初の回答のあと) で保存するので食い違いになり、両方を並べる。入力は消えない
  expect(q09Text()).toBe('新しい回答')
  expect(within(card(q09Title)).getByRole('group', { name: 'どちらを残しますか' })).toBeInTheDocument()
  expect(within(footer()).getByText('保存できなかった質問があります: Q-09')).toBeInTheDocument()
  expect(ui.onSend).toHaveBeenCalledTimes(1)
})

it('入力が消える不具合の再現 (送る前の保存が食い違う): 入力を残し、両方を並べ、送らない', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  await answerThenAgentResets(server, ui)
  await writeOther('新しい回答')
  // 画面が読んだあとに、ほかの書き手が選択を変えた
  server.q09 = q09('未回答', '', ['B'])
  await sendAndSettle(vi.mocked(ui.onSend), 1)
  expect(q09Text()).toBe('新しい回答')
  expect(within(card(q09Title)).getByRole('group', { name: 'どちらを残しますか' })).toBeInTheDocument()
  expect(ui.onSend).toHaveBeenCalledTimes(1)
})

it('入力が消える不具合の再現 (作業中に送る): 作業の終わりを待たずに、保存して送り、入力が残る', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  await answerThenAgentResets(server, ui)
  await ui.update({ working: true })
  await writeOther('新しい回答')
  await sendAndSettle(vi.mocked(ui.onSend), 1)
  expect(within(footer()).queryByRole('status')).toBeNull()
  expect(q09Text()).toBe('新しい回答')
  expect(server.q09).toMatchObject({ status: '回答済', answer: '新しい回答' })
  expect(ui.onSend).toHaveBeenCalledTimes(2)
  expect(ui.onSend).toHaveBeenLastCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02, Q-09')
})

// 仮説 1 (mergeFetched は保存済みで未変更の編集を、版を比べずに取り直しの内容で置き換える)。
// 5.1 で再現し、5.5 で直した (読み込みの応答は、あとから始めた読み込みが画面に入っていれば捨てる)。直す前は: 送信の取り直し (send の 3.) の mergeFetched が、保存済みで未変更の Q-09 の編集を捨てるので、
// 保存より前に始まった取り直し (effect の読み込み) の応答があとから届くと、savedAt で比べる相手が無く、版も比べずに
// 「未回答・空」で置き換える。effect どうしは abort で古い応答を捨てるが、send の読み込みとの前後は見ていない
it('仮説 1:ターンの終わりの取り直しが遅れ、送信の取り直しのあとに返っても、保存して送った入力が消えない', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  // ターンの終わりの取り直しは、戻した直後の内容 (未回答・空) を読んだまま応答が遅れる
  let releaseRead!: () => void
  await answerThenAgentResets(server, ui, () => {
    server.readGate = new Promise<void>((resolve) => { releaseRead = resolve })
  })
  server.readGate = undefined
  await writeOther('新しい回答')
  await sendAndSettle(vi.mocked(ui.onSend), 1)
  expect(ui.onSend).toHaveBeenLastCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02, Q-09')
  expect(server.q09.answer).toBe('新しい回答')
  expect(q09Text()).toBe('新しい回答')
  // 送ったあとに、古い取り直しの応答が返る
  await act(async () => { releaseRead() })
  expect(q09Text()).toBe('新しい回答')
})

// 仮説 2 (版がハッシュなので、回答を空に戻すと回答前の版と同じになる)。
// 5.1 では再現しなかった: ABA で古い版の保存が食い違いにならずに通る (9.6 の取りこぼし) が、入力は保存され、画面にも残った。
// 5.3 で版を整数 (書くたびに増える) にしたので ABA は無くなった。間に書き換わっていれば食い違いになり、入力を残して両方を並べる
it('仮説 2: 回答前に読んだ版のまま書くと、間に書き換わっていれば (内容が元に戻っていても) 食い違いになり、入力は消えずに残る', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  const preAnswerRev = server.q09.rev
  // 画面の外 (スペックの画面など) で最初の回答が書かれ、エージェントが戻すまで、この画面は取り直していない
  server.q09 = q09('回答済', '最初の回答')
  server.q09 = q09('未回答', '')
  // 内容は元と同じでも、版は進んでいる
  expect(server.q09.rev).not.toBe(preAnswerRev)
  expect(Number(server.q09.rev)).toBeGreaterThan(Number(preAnswerRev))
  await writeOther('新しい回答')
  await sendAndSettle(vi.mocked(ui.onSend), 0)
  expect(sent('Q-09').body).toMatchObject({ answer: '新しい回答', base_rev: preAnswerRev })
  // 黙って上書きせず、両方を並べる。入力は残り、送らない
  expect(server.q09.answer).toBe('')
  expect(q09Text()).toBe('新しい回答')
  expect(within(card(q09Title)).getByRole('group', { name: 'どちらを残しますか' })).toBeInTheDocument()
  expect(ui.onSend).not.toHaveBeenCalled()
})

// 5.5: 読み込みの応答は、あとから始めた読み込みが画面に入っていれば捨てる。利用者が触れていない質問でも、
// 古い応答で新しい内容を戻さない
it('取り直しの応答が遅れ、あとから始めた送信の読み込みが先に入ったら、触れていない質問も古い内容に戻さない', async () => {
  fakeTimers()
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  // 作業の終わりに取り直すが、応答が遅れる (中身は要求を受けた時点の「未回答」)
  let releaseRead!: () => void
  server.readGate = new Promise<void>((resolve) => { releaseRead = resolve })
  await ui.reread()
  server.readGate = undefined
  // その間に、エージェントが Q-09 に回答を書いた (この画面では Q-09 に触れていない)
  server.q09 = q09('回答済', '外で書いた回答')
  await sendAndSettle(vi.mocked(ui.onSend), 0)
  expect(ui.onSend).toHaveBeenLastCalledWith('QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02, Q-09')
  expect(within(card(q09Title)).getByText('回答済', { selector: '[data-status]' })).toBeInTheDocument()
  // 送信の読み込みより前に始めた取り直しの応答は、あとから返っても使わない
  await act(async () => { releaseRead() })
  expect(within(card(q09Title)).getByText('回答済', { selector: '[data-status]' })).toBeInTheDocument()
})

// 5.5 (5.2 の持ち越し): 読めなくなった質問の書きかけは画面に隠して残すが、離れるときにも保存しない (サーバーが断るだけなので)
it('読めなくなった質問の書きかけは、離れるときの保存で送らない', async () => {
  fakeTimers()
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  const server = q09Server(q09('未回答', ''))
  const ui = await mount()
  await writeOther('書きかけ')
  // 入力が止まる前に、エージェントが Q-09 を読めない形に書き換えた
  const broken: QaBroken = { kind: 'broken', id: 'Q-09', file: 'Q-09.yaml', problems: [], text: 'id: Q-09\n' }
  json(qaUrl, { ...doc2, questions: [auth, broken] })
  await ui.reread()
  expect(within(card('Q-09')).getByText('読み込めません')).toBeInTheDocument()
  cleanup()
  await wait(0)
  expect(puts('Q-09')).toHaveLength(0)
  expect(warn).not.toHaveBeenCalled()
  expect(server.q09.answer).toBe('')
  warn.mockRestore()
})

// --- 読み直しと送信をまたぐ一覧と開閉 (qa-list-view 3.2) ---

/** 一覧の行 (li) を、番号の順に */
const listRows = () => within(list()).getAllByRole('listitem')
/** 一覧の行のボタン (番号で選ぶ) */
const listRow = (id: string) => within(list()).getByRole('button', { name: new RegExp(`^${id}`) })
/** 一覧の上の数の行 */
const listCounts = () => list().querySelector('p')?.textContent
/** 一覧の行の中身: 番号・状況・件名・結論の一文 (出ていなければ null) */
const rowContent = (row: HTMLElement) => {
  const spans = [...row.querySelectorAll('button > span')]
  return {
    id: within(row).getByText(/^Q-\d+$/).textContent,
    status: within(row).getByText(/./, { selector: '[data-status]' }).textContent,
    title: spans[0].lastElementChild?.textContent,
    conclusion: spans[1]?.textContent ?? null,
  }
}
const expanded = (title: string) => toggle(title).getAttribute('aria-expanded')
/** 見出しの印 (閉じた質問だけに出る) と一覧の行の印 */
const marks = (id: string, title: string) => ({
  heading: card(title).querySelector('[data-unsaved]')?.getAttribute('data-unsaved') ?? null,
  row: listRow(id).querySelector('[data-unsaved]')?.getAttribute('data-unsaved') ?? null,
})
/** 新しい内容で読み直させる */
async function reloadWith(ui: Awaited<ReturnType<typeof mount>>, record: QaRecord) {
  json(qaUrl, record)
  await ui.reread()
}
/** doc の質問を番号で引き、状況やほかの項目を変えた写しを作る */
const changed = (id: string, change: Partial<QaQuestion>): QaQuestion => {
  const found = doc.questions.find(entry => entry.id === id) as QaQuestion
  return { ...found, ...change }
}

it('読み直すと、一覧の並び・件名・状況・結論の一文と、上の数を新しい内容に合わせる', async () => {
  const ui = await mount()
  expect(listRows().map(rowContent)).toEqual([
    { id: 'Q-01', status: '未回答', title: '保存先', conclusion: null },
    { id: 'Q-02', status: '回答済', title: '認証', conclusion: null },
    { id: 'Q-03', status: '回答済(変更)', title: '画面', conclusion: null },
    { id: 'Q-04', status: '確定', title: '言語', conclusion: '結論の一文がありません' },
    { id: 'Q-05', status: '取り下げ', title: '旧案', conclusion: '結論の一文がありません' },
  ])
  expect(listCounts()).toBe('未回答 1・回答済 2・確定 1・取り下げ 1')
  // エージェントが、Q-01 と Q-03 を確定にし、Q-02 の件名を直し、Q-04 を消し、Q-05 に理由を書き、Q-06 を足した
  await reloadWith(ui, {
    ...doc,
    questions: [
      changed('Q-01', { status: '確定', answer: 'S3', conclusion: 'S3 に保存する' }),
      changed('Q-02', { title: '認証の方式' }),
      changed('Q-03', { status: '確定', conclusion: '狭い幅にも合わせる' }),
      changed('Q-05', { conclusion: '前提が変わったため取り下げ' }),
      question('Q-06', '通知', '未回答', '通知は要りますか'),
    ],
  })
  expect(listRows().map(rowContent)).toEqual([
    { id: 'Q-01', status: '確定', title: '保存先', conclusion: 'S3 に保存する' },
    { id: 'Q-02', status: '回答済', title: '認証の方式', conclusion: null },
    { id: 'Q-03', status: '確定', title: '画面', conclusion: '狭い幅にも合わせる' },
    { id: 'Q-05', status: '取り下げ', title: '旧案', conclusion: '前提が変わったため取り下げ' },
    { id: 'Q-06', status: '未回答', title: '通知', conclusion: null },
  ])
  expect(listCounts()).toBe('未回答 1・回答済 1・確定 2・取り下げ 1')
  // 送信の帯の数と同じ数え方のまま
  expect(counts()).toBe(listCounts())
})

it('読み直しで回答済が確定になると、手で開けていても閉じる。変わらない質問の開閉はそのまま', async () => {
  const ui = await mount()
  // Q-02 は手で閉じてから開け直す (手で開けた状態)。Q-04 (確定) も手で開ける
  await openCard('Q-02 認証')
  await openCard('Q-02 認証')
  await openCard('Q-04 言語')
  expect(expanded('Q-02 認証')).toBe('true')
  expect(expanded('Q-04 言語')).toBe('true')
  await reloadWith(ui, {
    ...doc,
    questions: doc.questions.map(entry => entry.id === 'Q-02'
      ? changed('Q-02', { status: '確定', conclusion: '認証は付けない' }) : entry),
  })
  expect(expanded('Q-02 認証')).toBe('false')
  expect(within(card('Q-02 認証')).queryByRole('textbox')).toBeNull()
  // 閉じた見出しの下に結論の一文が見える (本体の「結論」の節は隠れている)
  expect(within(card('Q-02 認証')).getAllByText('認証は付けない').filter(el => el.closest('[hidden]') === null))
    .toHaveLength(1)
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-03 画面')).toBe('true')
  // 状況が変わっていない確定の質問は、手で開けたまま
  expect(expanded('Q-04 言語')).toBe('true')
})

it('読み直しで確定になっても、保存に失敗した入力や食い違いがあれば閉じず、保存や選択を終えた後も自動では閉じない', async () => {
  fakeTimers()
  const ui = await mount()
  // エージェントが Q-01〜Q-03 を確定にした内容
  const settledQ02 = changed('Q-02', { status: '確定', answer: 'OAuth にする', conclusion: 'OAuth にする', rev: 'rev-agent-2' })
  const settledDoc: QaRecord = {
    ...doc,
    questions: [
      changed('Q-01', { status: '確定', answer: 'GCS', conclusion: 'GCS に保存する', rev: 'rev-agent-1' }),
      settledQ02,
      changed('Q-03', { status: '確定', conclusion: '狭い幅にも合わせる' }),
      doc.questions[3], doc.questions[4],
    ],
  }
  // 画面が読み直す前に、Q-01 は保存に失敗し、Q-02 は (すでに確定になっていたファイルと) 食い違う。Q-03 は入力が無い
  handlers.set(answerUrl('Q-01'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  await type('Q-01', 'S3')
  await blur('Q-01')
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: 'conflict', current: settledQ02 }, { status: 409 }))
  await type('Q-02', 'パスワードだけ')
  await blur('Q-02')
  expect(within(card('Q-01 保存先')).getByText('保存できませんでした')).toBeInTheDocument()
  expect(within(card('Q-02 認証')).getByRole('group', { name: 'どちらを残しますか' })).toBeInTheDocument()
  await reloadWith(ui, settledDoc)
  // 入力の無い Q-03 は閉じる。入力が残る Q-01・Q-02 は開いたまま、入力と保存の表示も残る
  expect(expanded('Q-03 画面')).toBe('false')
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-02 認証')).toBe('true')
  expect(field('Q-01')).toHaveValue('S3')
  expect(within(card('Q-01 保存先')).getByText('保存できませんでした')).toBeInTheDocument()
  expect(field('Q-02')).toHaveValue('パスワードだけ')
  // Q-01 を保存し直し、Q-02 は「ファイルの内容にする」を選ぶ
  handlers.set(answerUrl('Q-01'), () => Response.json(changed('Q-01', { status: '回答済(変更)', answer: 'S3', rev: 'rev-saved' })))
  await act(async () => { fireEvent.click(within(card('Q-01 保存先')).getByRole('button', { name: 'もう一度保存' })) })
  await act(async () => { fireEvent.click(within(card('Q-02 認証')).getByRole('button', { name: 'ファイルの内容にする' })) })
  expect(within(card('Q-01 保存先')).getByText('保存しました')).toBeInTheDocument()
  expect(within(card('Q-02 認証')).queryByRole('group', { name: 'どちらを残しますか' })).toBeNull()
  // 入力が無くなっても、自動では閉じない
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-02 認証')).toBe('true')
  // 読み直しの後も、開いたまま (Q-01 は保存で回答済(変更) になった。Q-02 は確定のまま)
  await reloadWith(ui, {
    ...settledDoc,
    questions: settledDoc.questions.map(entry => entry.id === 'Q-01'
      ? changed('Q-01', { status: '回答済(変更)', answer: 'S3', rev: 'rev-saved' }) : entry),
  })
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-02 認証')).toBe('true')
  // 利用者が閉じれば閉じる
  await openCard('Q-02 認証')
  expect(expanded('Q-02 認証')).toBe('false')
})

it('読み直しで確定が未回答に戻ると、手で閉じていても開く。答えが要る質問どうし・決着した質問どうしの変化では開閉を変えない。加わった質問は状況どおりに出す', async () => {
  const ui = await mount()
  // Q-04 (確定) は手で開けてから閉じる。Q-01 (未回答) と Q-03 (回答済(変更)) は手で閉じる
  await openCard('Q-04 言語')
  await openCard('Q-04 言語')
  await openCard('Q-01 保存先')
  await openCard('Q-03 画面')
  expect(expanded('Q-04 言語')).toBe('false')
  expect(expanded('Q-01 保存先')).toBe('false')
  expect(expanded('Q-03 画面')).toBe('false')
  await reloadWith(ui, {
    ...doc,
    questions: [
      changed('Q-01', { status: '回答済', answer: 'S3' }),
      changed('Q-02', { status: '回答済(変更)' }),
      changed('Q-03', { status: '未回答', answer: '' }),
      changed('Q-04', { status: '未回答', answer: '' }),
      changed('Q-05', { status: '確定', conclusion: '旧案のまま進める' }),
      question('Q-06', '通知', '確定', '通知は要りますか', '要らない', { conclusion: '通知は出さない' }),
      question('Q-07', '権限', '未回答', '権限は分けますか'),
    ],
  })
  // 確定 → 未回答: 手で閉じていても開く
  expect(expanded('Q-04 言語')).toBe('true')
  expect(within(card('Q-04 言語')).getByRole('textbox', { name: 'Q-04 の回答' })).toBeVisible()
  // 答えが要る質問どうし: 手で閉じたまま、開いたまま
  expect(expanded('Q-01 保存先')).toBe('false')
  expect(expanded('Q-03 画面')).toBe('false')
  expect(expanded('Q-02 認証')).toBe('true')
  // 決着した質問どうし (取り下げ → 確定): 閉じたまま
  expect(expanded('Q-05 旧案')).toBe('false')
  // 加わった質問: 確定は閉じ、未回答は開く
  expect(expanded('Q-06 通知')).toBe('false')
  expect(expanded('Q-07 権限')).toBe('true')
  expect(within(card('Q-07 権限')).getByRole('textbox', { name: 'Q-07 の回答' })).toBeVisible()
  // 一覧にもその番号の場所に出る
  expect(listRows().map(row => rowContent(row).id)).toEqual(['Q-01', 'Q-02', 'Q-03', 'Q-04', 'Q-05', 'Q-06', 'Q-07'])
})

it('閉じた質問の保存待ちの入力は、一覧の行と見出しに印を出し、保存されると消える', async () => {
  fakeTimers()
  await mount()
  await type('Q-02', 'パスワードだけ')
  // 開いている間は、一覧の行にだけ印を出す
  expect(marks('Q-02', 'Q-02 認証')).toEqual({ heading: null, row: 'waiting' })
  await openCard('Q-02 認証')
  expect(marks('Q-02', 'Q-02 認証')).toEqual({ heading: 'waiting', row: 'waiting' })
  // 閉じていても自動の保存は動き、保存されると印が消える。閉じたまま
  handlers.set(answerUrl('Q-02'), () => Response.json(changed('Q-02', { answer: 'パスワードだけ', rev: 'rev-2' })))
  await wait(800)
  expect(puts('Q-02')).toHaveLength(1)
  expect(marks('Q-02', 'Q-02 認証')).toEqual({ heading: null, row: null })
  expect(expanded('Q-02 認証')).toBe('false')
})

it('閉じた質問の保存に失敗した入力は「保存できませんでした」の印を出し、保存し直すと消える', async () => {
  fakeTimers()
  await mount()
  await openCard('Q-04 言語')
  handlers.set(answerUrl('Q-04'), () => Response.json({ detail: '書き込めませんでした' }, { status: 500 }))
  await type('Q-04', '英語')
  await openCard('Q-04 言語')
  await wait(800)
  expect(marks('Q-04', 'Q-04 言語')).toEqual({ heading: 'failed', row: 'failed' })
  expect(within(card('Q-04 言語')).getByText('保存できませんでした', { selector: '[data-unsaved]' })).toBeInTheDocument()
  // 開くと、入力と失敗の知らせが残っている。保存し直すと印が消える
  await openCard('Q-04 言語')
  expect(field('Q-04')).toHaveValue('英語')
  handlers.set(answerUrl('Q-04'), () => Response.json(changed('Q-04', { status: '回答済(変更)', answer: '英語', rev: 'rev-2' })))
  await act(async () => { fireEvent.click(within(card('Q-04 言語')).getByRole('button', { name: 'もう一度保存' })) })
  await openCard('Q-04 言語')
  expect(marks('Q-04', 'Q-04 言語')).toEqual({ heading: null, row: null })
})

it('閉じた質問の食い違いは「競合」の印を出し、食い違いの選択を終えると消える', async () => {
  fakeTimers()
  await mount()
  conflictWith('OAuth にする')
  await type('Q-02', 'パスワードだけ')
  await openCard('Q-02 認証')
  await wait(800)
  expect(puts('Q-02')).toHaveLength(1)
  expect(marks('Q-02', 'Q-02 認証')).toEqual({ heading: 'conflict', row: 'conflict' })
  // 開くと、両方が並んでいる。「ファイルの内容にする」を選ぶと印が消える
  await openCard('Q-02 認証')
  await act(async () => { fireEvent.click(within(card('Q-02 認証')).getByRole('button', { name: 'ファイルの内容にする' })) })
  await openCard('Q-02 認証')
  expect(marks('Q-02', 'Q-02 認証')).toEqual({ heading: null, row: null })
})

it('閉じた質問に保存できていない入力がある状態で「回答を送信」を押すと、その質問を先に保存してから送る', async () => {
  const ui = await mount()
  await openCard('Q-04 言語')
  await type('Q-04', '英語')
  await openCard('Q-04 言語')
  expect(marks('Q-04', 'Q-04 言語')).toEqual({ heading: 'waiting', row: 'waiting' })
  const order: string[] = []
  handlers.set(answerUrl('Q-04'), () => {
    order.push('PUT')
    return Response.json(changed('Q-04', { status: '回答済(変更)', answer: '英語', rev: 'rev-2' }))
  })
  handlers.set(qaUrl, () => {
    order.push('GET')
    return Response.json({ ...doc, questions: doc.questions.map(entry => entry.id === 'Q-04'
      ? changed('Q-04', { status: '回答済(変更)', answer: '英語', rev: 'rev-2' }) : entry) })
  })
  vi.mocked(ui.onSend).mockImplementation(async () => { order.push('send'); return true })
  await clickSend()
  await waitForPass(() => expect(ui.onSend).toHaveBeenCalledTimes(1))
  expect(order).toEqual(['PUT', 'GET', 'send'])
  expect(sent('Q-04').body).toEqual({ answer: '英語', selected: null, base_rev: 'rev-Q-04' })
  expect(ui.onSend).toHaveBeenCalledWith(
    'QA ファイルに回答しました: .kiro/specs/demo/qa\n- 回答: Q-02\n- 回答を変更: Q-03, Q-04',
  )
  expect(marks('Q-04', 'Q-04 言語')).toEqual({ heading: null, row: null })
})

it('手で開け閉めした状態は、状況の変わらない読み直しの後も保たれる', async () => {
  const ui = await mount()
  await openCard('Q-01 保存先')
  await openCard('Q-02 認証')
  await openCard('Q-04 言語')
  const state = () => ['Q-01 保存先', 'Q-02 認証', 'Q-03 画面', 'Q-04 言語', 'Q-05 旧案'].map(expanded)
  expect(state()).toEqual(['false', 'false', 'true', 'true', 'false'])
  // 状況は変えず、回答と版だけを変えて読み直す (書き込みの数)
  await reloadWith(ui, {
    ...doc,
    questions: doc.questions.map(entry => changed(entry.id, {
      rev: `rev-${entry.id}-2`, ...(entry.id === 'Q-02' ? { answer: 'やっぱり要る' } : {}),
    })),
  })
  expect(field('Q-04')).toHaveValue('日本語')
  expect(state()).toEqual(['false', 'false', 'true', 'true', 'false'])
  // ターンの終わりの読み直しでも保たれる
  await ui.update({ working: true })
  await ui.update({ working: false })
  expect(calls(qaUrl)).toHaveLength(3)
  expect(state()).toEqual(['false', 'false', 'true', 'true', 'false'])
})

// --- 面談について (qa-list-view 3.3) ---

/** 面談の説明の 4 つの見出し (隠れていれば見つからない) */
const aboutHeadings = () => ['目的', '回答方法', '調べて分かったこと', '前提として進めること']
  .map(name => screen.queryByRole('heading', { name, level: 3 }))

it('「インタビューについて」は一覧の後・質問の前に閉じて出し、押すと 4 つの説明を今の並びで出し、もう一度押すと隠す', async () => {
  await show()
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  expect(before(list(), about())).toBe(true)
  expect(before(about(), card('Q-01 保存先'))).toBe(true)
  // 最初は説明が隠れている (外さずに隠すだけ)
  expect(aboutHeadings()).toEqual([null, null, null, null])
  expect(screen.getByText('冒頭の説明')).not.toBeVisible()
  // 開閉する中身を、ボタンから指す
  const body = document.getElementById(about().getAttribute('aria-controls') ?? '')
  expect(body).not.toBeNull()
  expect(body).toContainElement(screen.getByText('冒頭の説明'))
  await toggleAbout()
  expect(about()).toHaveAttribute('aria-expanded', 'true')
  const headings = aboutHeadings() as HTMLElement[]
  for (const heading of headings) expect(heading).toBeVisible()
  const order: Element[] = [
    about(),
    headings[0], screen.getByText('冒頭の説明'),
    headings[1], screen.getByText('選択肢を選んで「回答を送信」を押す'),
    headings[2], screen.getByText('調べた事柄 1'), screen.getByText('調べた事柄 2'),
    headings[3], screen.getByText('前提の事柄'),
    card('Q-01 保存先'),
  ]
  for (let i = 1; i < order.length; i += 1) expect(before(order[i - 1], order[i])).toBe(true)
  await toggleAbout()
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  expect(aboutHeadings()).toEqual([null, null, null, null])
  expect(screen.getByText('冒頭の説明')).not.toBeVisible()
  // 質問の開閉は変わらない
  expect(toggle('Q-01 保存先')).toHaveAttribute('aria-expanded', 'true')
  expect(toggle('Q-04 言語')).toHaveAttribute('aria-expanded', 'false')
})

it('「インタビューについて」はキーボードだけで選んで開け閉めでき、指で押せる高さを持つ', async () => {
  const user = userEvent.setup()
  await show()
  act(() => { about().focus() })
  expect(about()).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(about()).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('冒頭の説明')).toBeVisible()
  await user.keyboard(' ')
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  expect(about()).toHaveClass('min-h-11')
})

it('見出しの階層: 「インタビューについて」(h2) の下に説明の見出し (h3)、隠れた見出し「質問」(h2) の下に質問のカード (h3) を置く', async () => {
  await show()
  await toggleAbout()
  const aboutHeading = screen.getByRole('heading', { name: 'インタビューについて', level: 2 })
  const parts = aboutHeadings() as HTMLElement[]
  for (const heading of parts) expect(heading).toBeVisible()
  // 説明の見出しは「インタビューについて」のボタンの文字より大きくしない
  expect(parts[0].closest('.prose')).toHaveClass('prose-h3:text-base')
  // 質問のカードは「インタビューについて」の下ではなく、見出し「質問」の下に並ぶ (見た目には出さず、見出しでの移動に使う)
  const questions = screen.getByRole('heading', { name: '質問', level: 2 })
  expect(questions).toHaveClass('sr-only')
  expect(before(aboutHeading, parts[3])).toBe(true)
  expect(before(parts[3], questions)).toBe(true)
  expect(before(questions, card('Q-01 保存先'))).toBe(true)
  for (const item of screen.getAllByRole('article')) {
    expect(within(item).getAllByRole('heading')[0].tagName).toBe('H3')
  }
})

it('質問が 1 つも無ければ、見出し「質問」を出さない', async () => {
  json(qaUrl, { ...doc, questions: [] })
  await show()
  expect(about()).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: '質問' })).toBeNull()
})

it('「インタビューについて」の開閉は、読み直しの後も保たれる', async () => {
  const ui = await mount()
  await toggleAbout()
  await reloadWith(ui, { ...doc, interview: { ...doc.interview!, purpose: '新しい説明' } })
  expect(about()).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('新しい説明')).toBeVisible()
  await toggleAbout()
  // ターンの終わりの読み直しでも、閉じたまま
  await ui.update({ working: true })
  await ui.update({ working: false })
  expect(calls(qaUrl)).toHaveLength(3)
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByText('新しい説明')).not.toBeVisible()
})

it('面談の説明の 4 つの項目がすべて空 (空白だけを含む) なら「インタビューについて」を出さない', async () => {
  json(qaUrl, { ...doc, interview: { purpose: '  ', how_to_answer: '\n', findings: [], assumptions: [] } })
  await show()
  expect(queryAbout()).toBeNull()
  expect(list()).toBeInTheDocument()
  expect(screen.getAllByRole('article')).toHaveLength(5)
})

it('面談のファイルの知らせは、「インタビューについて」が閉じていても一覧の後・「インタビューについて」の前に見える', async () => {
  json(qaUrl, {
    ...doc,
    interview_problems: [
      { file: 'interview.yaml', field: 'findings', message: '空の項目があります', severity: 'notice' },
    ],
  })
  await show()
  const notice = screen.getByRole('region', { name: 'インタビューのファイルについての通知' })
  const line = () => within(notice).getByText('interview.yaml: findings: 空の項目があります')
  expect(line()).toBeVisible()
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  // 並びは 一覧 → 面談の誤り → 面談について → 質問
  expect(before(list(), notice)).toBe(true)
  expect(before(notice, about())).toBe(true)
  expect(before(about(), card('Q-01 保存先'))).toBe(true)
  await toggleAbout()
  expect(line()).toBeVisible()
  await toggleAbout()
  expect(line()).toBeVisible()
})

it('面談のファイルを読めないときは「インタビューについて」を出さず、誤りの知らせを一覧の後に出し、一覧と質問は出す', async () => {
  json(qaUrl, {
    ...doc,
    interview: null,
    interview_problems: [{ file: 'interview.yaml', field: '', message: 'YAML として読み込めません(3 行目)', severity: 'error' }],
  })
  await show()
  expect(queryAbout()).toBeNull()
  const notice = screen.getByRole('region', { name: 'インタビューのファイルを読み込めませんでした' })
  expect(before(list(), notice)).toBe(true)
  expect(before(notice, card('Q-01 保存先'))).toBe(true)
  expect(within(list()).getAllByRole('listitem')).toHaveLength(5)
  expect(screen.getAllByRole('article')).toHaveLength(5)
})

/** 一覧から質問へ移る (qa-list-view 3.4) */
type ScrollCall = { target: Element; options: unknown; expanded: string | null }
/**
 * scrollIntoView を呼ばれた要素と引数、そのときの見出しの開閉 (土台の補いが覚える。ここから後の分)。
 * 開閉は「開いた後の描画が済んでから位置を合わせる」ことを確かめるために覚える
 */
function spyScroll() {
  scrolledIntoView.length = 0
  watchScroll((element) => element.querySelector('[aria-expanded]')?.getAttribute('aria-expanded') ?? null)
  return {
    get calls(): ScrollCall[] {
      return scrolledIntoView.map(({ element, options, state }) => ({ target: element, options, expanded: state as string | null }))
    },
  }
}
/** 一覧の行を押す */
const jump = (id: string) => act(() => { fireEvent.click(listRow(id)) })

it('閉じた質問の行を押すと、その質問を開いてから枠の上端へ表示を移し、見出しのボタンに操作位置を移す', async () => {
  await mount()
  const scrolled = spyScroll()
  const heading = toggle('Q-04 言語')
  const focus = vi.spyOn(heading, 'focus')
  expect(expanded('Q-04 言語')).toBe('false')
  await jump('Q-04')
  expect(expanded('Q-04 言語')).toBe('true')
  // 開いた後の描画が済んでから、質問の枠 (article) の上端に位置を合わせる
  expect(scrolled.calls).toEqual([{ target: card('Q-04 言語'), options: { block: 'start' }, expanded: 'true' }])
  // 操作位置は見出しのボタンへ。余計なスクロールは起こさない
  expect(document.activeElement).toBe(heading)
  expect(focus).toHaveBeenCalledWith({ preventScroll: true })
  // 枠の上端には位置合わせの余白がある (送信の帯は下に留まるので、見出しは隠れない)
  expect(card('Q-04 言語')).toHaveClass('scroll-mt-3')
})

it('開いた質問の行を押すと、開いたままでその質問へ移る', async () => {
  await mount()
  const scrolled = spyScroll()
  expect(expanded('Q-02 認証')).toBe('true')
  await jump('Q-02')
  expect(expanded('Q-02 認証')).toBe('true')
  expect(scrolled.calls.map(call => call.target)).toEqual([card('Q-02 認証')])
  expect(document.activeElement).toBe(toggle('Q-02 認証'))
})

it('同じ行を続けて押しても、毎回その質問へ移る', async () => {
  await mount()
  const scrolled = spyScroll()
  await jump('Q-04')
  // 操作位置をよそへ移してから、もう一度同じ行を押す
  act(() => { listRow('Q-04').focus() })
  await jump('Q-04')
  expect(scrolled.calls.map(call => call.target)).toEqual([card('Q-04 言語'), card('Q-04 言語')])
  expect(expanded('Q-04 言語')).toBe('true')
  expect(document.activeElement).toBe(toggle('Q-04 言語'))
})

it('移っても、ほかの質問の開閉とどの質問の入力も変えない', async () => {
  fakeTimers()
  await mount()
  spyScroll()
  await type('Q-01', '書きかけの回答')
  await openCard('Q-05 旧案')
  await act(async () => { fireEvent.click(toggle('Q-02 認証')) })
  const before = ['Q-01 保存先', 'Q-02 認証', 'Q-03 画面', 'Q-05 旧案'].map(expanded)
  expect(before).toEqual(['true', 'false', 'true', 'true'])
  await jump('Q-04')
  expect(['Q-01 保存先', 'Q-02 認証', 'Q-03 画面', 'Q-05 旧案'].map(expanded)).toEqual(before)
  expect(field('Q-01')).toHaveValue('書きかけの回答')
  expect(expanded('Q-04 言語')).toBe('true')
})

it('読めない質問の行を押しても、その質問へ移り、見出しに操作位置を移す', async () => {
  json(qaUrl, { ...doc, questions: [doc.questions[0], brokenQ02, doc.questions[3]] })
  await mount()
  const scrolled = spyScroll()
  await jump('Q-02')
  const broken = card('Q-02')
  expect(scrolled.calls.map(call => [call.target, call.options])).toEqual([[broken, { block: 'start' }]])
  const heading = within(broken).getByRole('heading', { name: 'Q-02' })
  expect(heading).toHaveAttribute('tabindex', '-1')
  expect(document.activeElement).toBe(heading)
  expect(broken).toHaveClass('scroll-mt-3')
  // 読めない質問は開閉の操作を持たないまま
  expect(within(broken).queryByRole('button')).toBeNull()
  // ほかの質問の開閉は変えない
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-04 言語')).toBe('false')
})

/** 本文に渡す記録を、テストから差し替えられるようにした組み立て (読み直しと行を押すのを同じ描画に入れるため) */
function SwappableAnswers({ onReady }: { onReady: (replace: (record: QaRecord) => void) => void }) {
  const state = useQaAnswers({ source: projectQaSource('proj', 'demo'), working: false, onSend: async () => true })
  const [record, setRecord] = useState<QaRecord | null>(null)
  useEffect(() => { onReady(setRecord) }, [onReady])
  return <QaBody state={record ? { ...state, loaded: { kind: 'loaded', document: record } } : state} />
}

it('移る先の質問がもう無いときは、何もしない (後でその質問が戻っても、遅れて移らない)', async () => {
  let replaceRecord!: (record: QaRecord) => void
  const onReady = (replace: (record: QaRecord) => void) => { replaceRecord = replace }
  await act(async () => { render(<SwappableAnswers onReady={onReady} />) })
  const scrolled = spyScroll()
  const row = listRow('Q-04')
  const focused = document.activeElement
  // 行を押したのと同じ描画で、読み直しにより Q-04 が無くなる (行の押下より先に記録を差し替える)
  const without04 = { ...doc, questions: doc.questions.filter(entry => entry.id !== 'Q-04') }
  row.addEventListener('click', () => { replaceRecord(without04) })
  await act(async () => { fireEvent.click(row) })
  expect(screen.queryByRole('article', { name: 'Q-04 言語' })).toBeNull()
  expect(scrolled.calls).toEqual([])
  expect(document.activeElement).toBe(focused)
  // その後 Q-04 が戻っても、前に押した行の分で移らない
  await act(async () => { replaceRecord(doc) })
  expect(card('Q-04 言語')).toBeInTheDocument()
  expect(scrolled.calls).toEqual([])
  expect(document.activeElement).toBe(focused)
})

// --- 質問と「インタビューについて」の開閉の状態 (useQaOpen。qa-list-view 3.x・4.x・5.x・7.4) ---

/** doc の質問の状況を番号ごとに変えた記録 */
const withStatuses = (statuses: Record<string, QaQuestion['status']>): QaRecord => ({
  ...doc,
  questions: doc.questions.map(entry => (Object.hasOwn(statuses, entry.id) ? changed(entry.id, { status: statuses[entry.id] }) : entry)),
})

it('「インタビューについて」の開閉は、質問の開閉を変えない (7.4)', async () => {
  await mount()
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  await toggleAbout()
  expect(about()).toHaveAttribute('aria-expanded', 'true')
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-04 言語')).toBe('false')
  await toggleAbout()
  expect(about()).toHaveAttribute('aria-expanded', 'false')
})

it('最初の表示で、答えが要る質問は開き、決着した質問は閉じる (3.1, 3.2)', async () => {
  json(qaUrl, { ...doc, questions: [doc.questions[0], brokenQ02, doc.questions[3]] })
  await mount()
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-04 言語')).toBe('false')
})

it('見出しの開閉と一覧から開いた質問は 1 問だけ変わり、同じ側の中で状況が変わる読み直しの後も保つ (3.8, 5.5)', async () => {
  const ui = await mount()
  await openCard('Q-01 保存先')
  await jump('Q-04')
  expect(expanded('Q-01 保存先')).toBe('false')
  expect(expanded('Q-04 言語')).toBe('true')
  await reloadWith(ui, withStatuses({ 'Q-01': '回答済', 'Q-04': '取り下げ' }))
  expect(expanded('Q-01 保存先')).toBe('false')
  expect(expanded('Q-04 言語')).toBe('true')
})

it('読み直しで状況が変われば開閉し直す (4.1, 4.2)', async () => {
  const ui = await mount()
  await reloadWith(ui, withStatuses({ 'Q-02': '確定', 'Q-04': '未回答' }))
  expect(expanded('Q-02 認証')).toBe('false')
  expect(expanded('Q-04 言語')).toBe('true')
})

it('保存できていない入力があれば決着しても閉じず、入力が無くなっても閉じない (4.4, 4.5)', async () => {
  fakeTimers()
  const ui = await mount()
  const settledQ02 = changed('Q-02', { status: '確定', answer: 'OAuth にする', rev: 'rev-file' })
  handlers.set(answerUrl('Q-02'), () => Response.json({ detail: 'conflict', current: settledQ02 }, { status: 409 }))
  await type('Q-02', 'パスワードだけ')
  await blur('Q-02')
  await reloadWith(ui, { ...doc, questions: doc.questions.map(entry => (entry.id === 'Q-02' ? settledQ02 : entry)) })
  expect(expanded('Q-02 認証')).toBe('true')
  // 食い違いを「ファイルの内容にする」で終えて、保存できていない入力を無くす
  await act(async () => { fireEvent.click(within(card('Q-02 認証')).getByRole('button', { name: 'ファイルの内容にする' })) })
  expect(expanded('Q-02 認証')).toBe('true')
  await reloadWith(ui, { ...doc, questions: doc.questions.map(entry => (entry.id === 'Q-02' ? settledQ02 : entry)) })
  expect(expanded('Q-02 認証')).toBe('true')
})

it('読み直しに失敗している間を挟んでも、質問と「インタビューについて」の開閉を保つ', async () => {
  const ui = await mount()
  await openCard('Q-01 保存先')
  await jump('Q-04')
  await toggleAbout()
  handlers.set(qaUrl, () => Response.json({ detail: '読めません' }, { status: 500 }))
  await ui.reread()
  expect(screen.getByText('QA の記録を読み込めませんでした')).toBeInTheDocument()
  await reloadWith(ui, doc)
  expect(expanded('Q-01 保存先')).toBe('false')
  expect(expanded('Q-04 言語')).toBe('true')
  expect(about()).toHaveAttribute('aria-expanded', 'true')
})

it('面談が変わったら初めの状態に戻り、「インタビューについて」を閉じる (3.9, 7.4)', async () => {
  const ui = await mount()
  await openCard('Q-01 保存先')
  await jump('Q-04')
  await toggleAbout()
  json(otherUrl, { ...doc, path: '.kiro/specs/other/qa' })
  await ui.update({ spec: 'other' })
  expect(expanded('Q-01 保存先')).toBe('true')
  expect(expanded('Q-04 言語')).toBe('false')
  expect(about()).toHaveAttribute('aria-expanded', 'false')
})

it('面談が変わって読み込み中の間は、前の面談の「インタビューについて」を出さず、読めたら初めの状態で出す', async () => {
  const ui = await mount()
  await openCard('Q-04 言語')
  await toggleAbout()
  let finish!: (response: Response) => void
  handlers.set(otherUrl, () => new Promise<Response>((resolve) => { finish = resolve }))
  await ui.update({ spec: 'other' })
  expect(screen.getByText('読み込んでいます…')).toBeInTheDocument()
  expect(queryAbout()).toBeNull()
  await act(async () => { finish(Response.json({ ...doc, path: '.kiro/specs/other/qa' })) })
  expect(about()).toHaveAttribute('aria-expanded', 'false')
  expect(expanded('Q-04 言語')).toBe('false')
})
