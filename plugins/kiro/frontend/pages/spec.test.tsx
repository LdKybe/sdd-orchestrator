import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, isRouteErrorResponse, RouterProvider, useRouteError } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { SpecDetail, SpecOwner } from '../api'
import { HttpError } from '@/lib/api'
import { withWebChat } from '../host/web-chat'
import { SpecPage, specLoader } from './spec'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))

const detail = (overrides: Partial<SpecDetail>): SpecDetail => ({
  name: 'web-spec-viewer',
  phase: 'tasks-generated',
  approvals: { requirements: true, design: true, tasks: false },
  tasks: { state: 'counted', done: 3, total: 8 },
  updated_at: 1_700_000_000,
  change_size: null,
  work: null,
  waits: { approval: false, questions: [] },
  archived_at: null,
  // QA の記録 (`qa`) と一覧のファイルは旧い qa.md の位置に並び、旧い qa.md は名前の順で後ろに並ぶ (backend の specs.py)
  documents: ['brief.md', 'requirements.md', 'design.md', 'tasks.md', 'research.md', 'qa', 'qa/index.yaml', 'notes.md', 'qa.md'],
  baseline_reflected: [],
  requirements_rev: 'rev-1',
  revision: null,
  ...overrides,
})
const owner = (agent: string, name: string): { owner: SpecOwner } =>
  ({ owner: { agent, name, ended: false, orchestrating: false } })

const BASE = '/api/plugins/kiro/projects/alpha/specs/web-spec-viewer'
/** 既定のスペック: 書類 9 つ (QA の記録、一覧のファイル、旧い qa.md を含む)、担当は会話 s-1 */
function serveDefault() {
  json(`GET ${BASE}`, detail({}))
  json(`GET ${BASE}/documents/brief.md`, { name: 'brief.md', text: '# 概要\n\nブリーフの本文' })
  json(`GET ${BASE}/documents/tasks.md`, { name: 'tasks.md', text: '# タスク\n\n- [x] 済んだタスク\n- [ ] まだのタスク\n' })
  json(`GET ${BASE}/owner`, owner('s-1', '要件を書いた会話'))
}

function Failure() {
  const error = useRouteError()
  const status = error instanceof HttpError ? error.status : isRouteErrorResponse(error) ? error.status : 'other'
  return <p>失敗 {status}</p>
}

// このページだけの仮のルート。ルートへの登録は router.tsx で行う
const Page = withWebChat(SpecPage)
let router: ReturnType<typeof createMemoryRouter>
async function open(path: string) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/specs/:spec', Component: Page, loader: specLoader, errorElement: <Failure /> },
      { path: '/projects/:project/specs/:spec/:doc', Component: Page, loader: specLoader, errorElement: <Failure /> },
      { path: '/chat/:id', element: <p>会話の画面</p> },
    ], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
}

/** アーカイブのほかに、書き換える操作が無いこと。readOnlyButtons は読むだけのボタン (コードの枠のコピーなど) の名前 */
function expectNoWriteControls(readOnlyButtons: string[] = []) {
  expect(screen.queryAllByRole('button').map((b) => b.getAttribute('aria-label') ?? b.textContent)
    .filter((name) => !readOnlyButtons.includes(name ?? ''))).toEqual(['アーカイブ'])
  expect(screen.queryAllByRole('textbox')).toHaveLength(0)
  for (const box of screen.queryAllByRole('checkbox')) expect(box).toBeDisabled()
}

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it('書類の指定が無いとき、進み具合と、決まった順の書類のリンクと、先頭の書類の本文を出す', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer')

  expect(screen.getByRole('heading', { level: 1, name: 'web-spec-viewer' })).toBeVisible()
  const progress = screen.getByRole('list', { name: '進み具合' })
  expect(progress).toHaveTextContent('段階 タスク')
  expect(progress).toHaveTextContent('承認 要件 済 設計 済 タスク 未')
  expect(progress).toHaveTextContent('タスク 3 / 8')

  const docs = within(screen.getByRole('navigation', { name: 'ドキュメント' })).getAllByRole('link')
  // QA の記録は「QA」と出す (アドレスの名前は qa のまま)。一覧のファイルの / はアドレスの 1 つの部品に符号化する
  expect(docs.map((l) => l.textContent)).toEqual(
    ['brief.md', 'requirements.md', 'design.md', 'tasks.md', 'research.md', 'QA', 'qa/index.yaml', 'notes.md', 'qa.md'])
  expect(docs.map((l) => l.getAttribute('href'))).toEqual(
    ['brief.md', 'requirements.md', 'design.md', 'tasks.md', 'research.md', 'qa', 'qa%2Findex.yaml', 'notes.md', 'qa.md']
      .map((d) => `/projects/alpha/specs/web-spec-viewer/${d}`))
  expect(docs[0]).toHaveAttribute('aria-current', 'page')

  expect(screen.getByRole('heading', { level: 1, name: '概要' })).toBeVisible()
  expect(screen.getByText('ブリーフの本文')).toBeVisible()
  // 先頭の書類だけを読み、ほかの書類は取りに行かない
  expect(fetchMock.mock.calls.map(([url]) => url).filter((u) => u.includes('/documents/'))).toEqual([`${BASE}/documents/brief.md`])
  expectNoWriteControls()
})

it('書類を指定したアドレスでは、その書類を出し、チェックボックスは切り替えられない', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer/tasks.md')

  expect(screen.getByRole('link', { name: 'tasks.md' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('link', { name: 'brief.md' })).not.toHaveAttribute('aria-current')
  expect(screen.getByText('済んだタスク')).toBeVisible()
  expect(screen.queryByText('ブリーフの本文')).toBeNull()
  const boxes = screen.getAllByRole('checkbox')
  expect(boxes).toHaveLength(2)
  expect(boxes[0]).toBeChecked()
  expect(boxes[1]).not.toBeChecked()
  for (const box of boxes) expect(box).toBeDisabled()
  expectNoWriteControls()
})

it('書いた会話の欄を出さず、スペックを書いた会話を探す口も呼ばない', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer')
  await act(async () => {})

  expect(screen.getByText('ブリーフの本文')).toBeVisible()
  expect(screen.queryByText(/^書いた会話/)).toBeNull()
  expect(screen.queryByRole('region', { name: '書いた会話' })).toBeNull()
  expect(fetchMock.mock.calls.some(([url]) => url.includes('/sessions'))).toBe(false)
})

it('書類が 1 つも無いスペックでは、本文の代わりに無いことを示す文言を出す', async () => {
  json(`GET ${BASE}`, detail({ documents: [] }))
  json(`GET ${BASE}/owner`, { owner: null })
  await open('/projects/alpha/specs/web-spec-viewer')
  await act(async () => {})

  expect(screen.getByText('ドキュメントがありません')).toBeVisible()
  expect(screen.queryByRole('navigation', { name: 'ドキュメント' })).toBeNull()
  expect(fetchMock.mock.calls.some(([url]) => url.includes('/documents/'))).toBe(false)
})

it('同じスペックの中で書類を切り替えても、会話は取り直さない', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer')
  await act(async () => { await router.navigate('/projects/alpha/specs/web-spec-viewer/tasks.md') })
  expect(screen.getByText('済んだタスク')).toBeVisible()
  // 見出しの「会話に戻る」が 1 回だけ
  expect(fetchMock.mock.calls.filter(([url]) => url.endsWith('/owner'))).toHaveLength(1)
})

it('スペックが無いとき、画面の中に「見つかりません」と「スペック一覧に戻る」を出す', async () => {
  handlers.set('GET /api/plugins/kiro/projects/alpha/specs/nope', () => new Response('{"detail":"Not Found"}', { status: 404 }))
  await open('/projects/alpha/specs/nope')
  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', `/projects/alpha/specs`)
  expect(screen.queryByText(/失敗/)).toBeNull()
})

it('指定した書類がスペックに無いとき、画面の中に「見つかりません」と「スペック一覧に戻る」を出す', async () => {
  serveDefault()
  handlers.set(`GET ${BASE}/documents/missing.md`, () => new Response('{"detail":"Not Found"}', { status: 404 }))
  await open('/projects/alpha/specs/web-spec-viewer/missing.md')
  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', `/projects/alpha/specs`)
  expect(screen.queryByText(/失敗/)).toBeNull()
})

const QA_DOC = {
  path: '.kiro/specs/web-spec-viewer/qa',
  interview: { purpose: '保存先を決める', how_to_answer: '選んで送信する', findings: [], assumptions: [] },
  interview_problems: [],
  questions: [{
    kind: 'question', id: 'Q-01', title: '保存先', status: '未回答', answer: '', rev: '1',
    background: '', question: '保存先はどこにしますか', why: '', recommendation: '', conclusion: '', history: [],
    select: 'single', choices: [
      { id: 'A', text: 'S3', recommended: false, selected: false },
      { id: 'B', text: 'ローカルのディスク', recommended: true, selected: false },
    ],
  }],
}
/**
 * QA の記録 (qa) を開いたときに QA の枠が取りに行くもの (QA の記録、作業中の判定、送り先、会話の設定)。
 * `documents/qa` は backend では 404 なので用意しない (取りに行けば想定外のリクエストで落ちる)
 */
function serveQa() {
  json(`GET ${BASE}/qa`, QA_DOC)
  json('GET /api/projects/alpha/running', { running: false })
  json(`GET ${BASE}/owner`, owner('s-qa', '面談の会話'))
  json('GET /api/chat/options', { models: [{ id: 'sonnet', label: 'Sonnet', efforts: ['high'] }],
    default_model: 'sonnet', efforts: ['high'], default_effort: 'high' })
}
const sendBar = () => screen.getByRole('group', { name: '回答の送信' })

it('QA の記録 (qa) を開くと、本文を取りに行かずに回答欄と送信の帯を出し、切り替えの列はそのまま出す', async () => {
  serveDefault()
  serveQa()
  await open('/projects/alpha/specs/web-spec-viewer/qa')
  await act(async () => {})

  expect(screen.getByRole('link', { name: 'QA' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('link', { name: 'qa.md' })).not.toHaveAttribute('aria-current')
  expect(within(screen.getByRole('navigation', { name: 'ドキュメント' })).getAllByRole('link')).toHaveLength(9)
  expect(screen.getByRole('textbox', { name: 'Q-01 の回答' })).toBeEnabled()
  expect(screen.getByRole('checkbox', { name: /^B(\s|$)/ })).toBeEnabled()
  // 送り先は、スペックの担当の会話
  expect(within(sendBar()).getByText(/送り先:/)).toHaveTextContent('送り先: 面談の会話')
  expect(within(sendBar()).getByRole('button', { name: /回答を送信/ })).toBeInTheDocument()
  // 本文 (documents/qa は backend で 404) は取りに行かない
  expect(fetchMock.mock.calls.some(([url]) => url.includes('/documents/'))).toBe(false)
  // 担当は、見出しの「会話に戻る」と送り先が 1 回ずつ引く
  expect(fetchMock.mock.calls.map(([url]) => url).filter((u) => u.endsWith('/owner'))).toEqual([`${BASE}/owner`, `${BASE}/owner`])
})

it('QA の記録の「回答を送信」は、スペックの担当の会話へ送り、スペックの画面に残って送れたことを出す', async () => {
  serveDefault()
  serveQa()
  json('POST /api/sessions/s-qa/messages', { session_id: 's-qa', item_id: 'item-1', after: 3 })
  // 回答済みの質問があるときだけ送れる
  json(`GET ${BASE}/qa`, { ...QA_DOC, questions: [{ ...QA_DOC.questions[0], status: '回答済', answer: 'ローカルにする' }] })
  await open('/projects/alpha/specs/web-spec-viewer/qa')
  await act(async () => {})

  await act(async () => { fireEvent.click(within(sendBar()).getByRole('button', { name: /回答を送信/ })) })
  // その会話の送信の口へ、送り方の項目を付けずに送る
  const sends = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')
  expect(sends.map(([url]) => url)).toEqual(['/api/sessions/s-qa/messages'])
  expect(JSON.parse(String(sends[0][1]?.body))).not.toHaveProperty('priority')
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/web-spec-viewer/qa')
  expect(within(sendBar()).getByRole('status')).toHaveTextContent('送信しました(送り先: 面談の会話)')
})

it('一覧のファイル (qa/index.yaml) は、リンクから開くと読むだけの本文として出し、回答欄は出さない', async () => {
  serveDefault()
  json(`GET ${BASE}/documents/qa%2Findex.yaml`, { name: 'qa/index.yaml', text: '一覧のファイルの本文' })
  await open('/projects/alpha/specs/web-spec-viewer')

  await act(async () => { fireEvent.click(screen.getByRole('link', { name: 'qa/index.yaml' })) })
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/web-spec-viewer/qa%2Findex.yaml')
  expect(screen.getByText('一覧のファイルの本文')).toBeVisible()
  expect(screen.getByRole('link', { name: 'qa/index.yaml' })).toHaveAttribute('aria-current', 'page')
  expect(screen.queryByRole('group', { name: '回答の送信' })).toBeNull()
  expectNoWriteControls(['コピー'])
})

it('一覧のファイルは、Markdown として読まず、コメントの行も含めてそのままの文字で出す', async () => {
  serveDefault()
  const text = '# 機械が作る写しです。手で書き換えないでください\nquestions:\n  - id: Q-01\n    title: "```"\n'
  json(`GET ${BASE}/documents/qa%2Findex.yaml`, { name: 'qa/index.yaml', text })
  await open('/projects/alpha/specs/web-spec-viewer/qa%2Findex.yaml')

  // コメントの行は見出しにならない
  expect(screen.queryByRole('heading', { name: /機械が作る写し/ })).toBeNull()
  const code = screen.getByRole('article').querySelector('code')!
  expect(code.textContent).toBe(text)
})

it('QA の記録が無いスペックで qa を指したとき、画面の中に「見つかりません」を出し、本文の口は呼ばない', async () => {
  json(`GET ${BASE}`, detail({ documents: ['requirements.md'] }))
  await open('/projects/alpha/specs/web-spec-viewer/qa')
  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', `/projects/alpha/specs`)
  expect(screen.queryByText(/失敗/)).toBeNull()
  expect(fetchMock.mock.calls.some(([url]) => url.includes('/documents/'))).toBe(false)
})

it('一覧のファイルのアドレスを直接開いても、その本文を出す', async () => {
  serveDefault()
  json(`GET ${BASE}/documents/qa%2Findex.yaml`, { name: 'qa/index.yaml', text: '一覧のファイルの本文' })
  await open('/projects/alpha/specs/web-spec-viewer/qa%2Findex.yaml')

  expect(screen.getByText('一覧のファイルの本文')).toBeVisible()
  expect(screen.getByRole('link', { name: 'qa/index.yaml' })).toHaveAttribute('aria-current', 'page')
  expectNoWriteControls(['コピー'])
})

it('旧い形式の qa.md は、回答欄の無い普通の書類として本文を出す', async () => {
  serveDefault()
  json(`GET ${BASE}/documents/qa.md`, { name: 'qa.md', text: '# 旧い QA\n\n読むだけの QA の本文' })
  await open('/projects/alpha/specs/web-spec-viewer/qa.md')
  await act(async () => {})

  expect(screen.getByRole('link', { name: 'qa.md' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('link', { name: 'QA' })).not.toHaveAttribute('aria-current')
  expect(screen.getByText('読むだけの QA の本文')).toBeVisible()
  expect(screen.queryByRole('group', { name: '回答の送信' })).toBeNull()
  // QA の枠が使う口は呼ばない
  expect(fetchMock.mock.calls.some(([url]) => url === `${BASE}/qa` || url.includes('?document='))).toBe(false)
  expectNoWriteControls()
})

it('QA の記録の送信の帯は、画面のスクロールする枠の下に留まる (間に overflow を持つ要素を挟まない)', async () => {
  serveDefault()
  serveQa()
  await open('/projects/alpha/specs/web-spec-viewer/qa')
  await act(async () => {})

  const sticky = sendBar().parentElement!
  expect(sticky).toHaveClass('sticky', 'bottom-0')
  let element = sticky.parentElement!
  while (!element.classList.contains('overflow-y-auto')) {
    expect(element.className).not.toMatch(/overflow-/)
    element = element.parentElement!
  }
  // スクロールする枠そのものには余白を付けない (帯が枠の下端から浮かない)
  expect(element.className).not.toMatch(/(^|\s)p[by]?-/)
})

it('QA の記録とほかの書類を切り替えると、回答欄はほかの書類では出ず、読むだけの表示に戻る', async () => {
  serveDefault()
  serveQa()
  await open('/projects/alpha/specs/web-spec-viewer/tasks.md')
  expectNoWriteControls()

  await act(async () => { await router.navigate('/projects/alpha/specs/web-spec-viewer/qa') })
  await act(async () => {})
  expect(screen.getByRole('textbox', { name: 'Q-01 の回答' })).toBeInTheDocument()
  expect(sendBar()).toBeInTheDocument()

  await act(async () => { await router.navigate('/projects/alpha/specs/web-spec-viewer/tasks.md') })
  expect(screen.getByText('済んだタスク')).toBeVisible()
  expect(screen.queryByRole('group', { name: '回答の送信' })).toBeNull()
  expectNoWriteControls()
  // 書類を切り替えても、担当は取り直さない (見出しの「会話に戻る」と送り先が 1 回ずつ)
  expect(fetchMock.mock.calls.filter(([url]) => url.endsWith('/owner'))).toHaveLength(2)
})

it('エージェントの指定があれば、そのワークツリーから読み、ブランチの写しであることを出し、書類のリンクにも指定を付ける', async () => {
  const q = '?agent=a1'
  json(`GET ${BASE}${q}`, detail({ documents: ['brief.md', 'tasks.md'] }))
  json(`GET ${BASE}/documents/brief.md${q}`, { name: 'brief.md', text: '# 概要\n\nワークツリーの本文' })
  json(`GET ${BASE}/owner${q}`, { owner: null })
  json('GET /api/sessions/a1/info', { project: 'alpha', worktree: { path: '/w/alpha/a1', branch: 'agent/a1', exists: true }, ended: false, archived_at: null, blocked: null })
  await open(`/projects/alpha/specs/web-spec-viewer${q}`)
  expect(screen.getByText('ワークツリーの本文')).toBeVisible()
  expect(screen.getByText('agent/a1')).toBeVisible()
  expect(screen.getByText(/のコピーです/)).toBeVisible()
  expect(screen.getByRole('link', { name: 'tasks.md' })).toHaveAttribute('href', `/projects/alpha/specs/web-spec-viewer/tasks.md${q}`)
})

it('見出しの行に「会話に戻る」を置き、スペックの担当の会話へ移る', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer')
  const back = await screen.findByRole('link', { name: '会話に戻る: 要件を書いた会話' })
  expect(back).toHaveAttribute('href', '/chat/s-1')
  expect(back.closest('header')).toContainElement(screen.getByRole('heading', { level: 1, name: 'web-spec-viewer' }))
})

it('「会話に戻る」は、担当が無ければ押せないボタンで理由を示す', async () => {
  serveDefault()
  json(`GET ${BASE}/owner`, { owner: null })
  await open('/projects/alpha/specs/web-spec-viewer')
  expect(await screen.findByRole('button', { name: '会話に戻る: このスペックの担当の会話はありません' })).toBeDisabled()
})

it('反映した先の機能があれば、進み具合の下に「現行仕様:」と機能のリンクを並べる (3.3、3.4)', async () => {
  serveDefault()
  json(`GET ${BASE}`, detail({ baseline_reflected: ['agent-roles', 'web-chat'] }))
  await open('/projects/alpha/specs/web-spec-viewer')

  const group = screen.getByText('現行仕様:').parentElement!
  const links = within(group).getAllByRole('link')
  expect(links.map((l) => [l.textContent, l.getAttribute('href')])).toEqual([
    ['agent-roles', '/projects/alpha/baseline/agent-roles'],
    ['web-chat', '/projects/alpha/baseline/web-chat'],
  ])
  expect(group).toHaveClass('flex-wrap')
  expect(group.closest('header')).not.toBeNull()
})

it('反映した先が無ければ、「現行仕様:」を出さない', async () => {
  serveDefault()
  await open('/projects/alpha/specs/web-spec-viewer')
  expect(screen.getByText('ブリーフの本文')).toBeVisible()
  expect(screen.queryByText('現行仕様:')).toBeNull()
})

it('?agent= で開いたときは、反映した先のリンクに同じ ?agent= を付ける (3.5)', async () => {
  const q = '?agent=a1'
  json(`GET ${BASE}${q}`, detail({ documents: ['brief.md'], baseline_reflected: ['agent-roles'] }))
  json(`GET ${BASE}/documents/brief.md${q}`, { name: 'brief.md', text: '# 概要\n\nワークツリーの本文' })
  json(`GET ${BASE}/owner${q}`, { owner: null })
  json('GET /api/sessions/a1/info', { project: 'alpha', worktree: { path: '/w/alpha/a1', branch: 'agent/a1', exists: true }, ended: false, archived_at: null, blocked: null })
  await open(`/projects/alpha/specs/web-spec-viewer${q}`)

  expect(screen.getByRole('link', { name: 'agent-roles' })).toHaveAttribute('href', `/projects/alpha/baseline/agent-roles${q}`)
})
