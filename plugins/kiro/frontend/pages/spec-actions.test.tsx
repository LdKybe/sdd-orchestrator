import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { SpecDetail, SpecOwner } from '../api'
import { withWebChat } from '../host/web-chat'
import { SpecPage, specLoader } from './spec'
import { waitForPass } from '../test/waits'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

// 要件の承認・修正の依頼・アーカイブ (SpecPage を通して)

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown, status = 200) => handlers.set(key, () => Response.json(data, { status }))
const bodies = (method: string, url: string) => fetchMock.mock.calls
  .filter(([path, init]) => path === url && (init?.method ?? 'GET') === method).map(([, init]) => JSON.parse(String(init?.body)) as unknown)
const count = (url: string) => fetchMock.mock.calls.filter(([path]) => path === url).length

const detail = (overrides: Partial<SpecDetail> = {}): SpecDetail => ({
  name: 'cart', phase: 'requirements-generated', approvals: { requirements: false, design: false, tasks: false },
  tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1_700_000_000, change_size: null, work: null,
  waits: { approval: true, questions: [] }, archived_at: null, documents: ['brief.md', 'requirements.md', 'qa'],
  baseline_reflected: [], requirements_rev: 'rev-1', revision: null, ...overrides,
})
const NO_WAITS = { approval: false, questions: [] }
const FILE = '.kiro/specs/cart/revisions/RR-01.yaml'
const APPROVED = detail({ waits: NO_WAITS, approvals: { requirements: true, design: false, tasks: false }, requirements_rev: 'rev-1' })
const REVISED = detail({ waits: NO_WAITS, revision: { id: 'RR-01', file: FILE, text: '要件 2 を直す。\n要件 3 も。' } })

const BASE = '/api/plugins/kiro/projects/alpha/specs/cart'
const DOCUMENT = `${BASE}/documents/requirements.md`
const MESSAGES = '/api/sessions/s-1/messages'
const owner = (overrides: Partial<SpecOwner> = {}): { owner: SpecOwner } =>
  ({ owner: { agent: 's-1', name: 'カートを作る', ended: false, orchestrating: true, ...overrides } })

const WebPage = withWebChat(SpecPage)
let router: ReturnType<typeof createMemoryRouter>
async function open(doc = 'requirements.md', { Page = WebPage, query = '' } = {}) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/specs/:spec', Component: Page, loader: specLoader },
      { path: '/projects/:project/specs/:spec/:doc', Component: Page, loader: specLoader },
    ], { initialEntries: [`/projects/alpha/specs/cart/${doc}${query}`] })
    render(<RouterProvider router={router} />)
  })
  await act(async () => {})
}
const button = (name: string) => screen.getByRole('button', { name })
const press = async (name: string) => { await act(async () => { fireEvent.click(button(name)) }); await act(async () => {}) }
const write = (text: string) => fireEvent.change(screen.getByRole('textbox', { name: '要件の修正点' }), { target: { value: text } })
const bar = () => screen.getByRole('group', { name: '要件の承認' })

beforeEach(() => {
  server.use(fetchRoutes(fetchMock))
  json(`GET ${BASE}`, detail())
  json(`GET ${DOCUMENT}`, { name: 'requirements.md', text: '要件の本文' })
  json(`GET ${BASE}/documents/brief.md`, { name: 'brief.md', text: '概要の本文' })
  json(`GET ${BASE}/owner`, owner())
  json('GET /api/chat/options', { models: [], default_model: 'opus', efforts: [], default_effort: 'high' })
  json('GET /api/sessions/s-1/model', { model: 'opus', effort: 'high' })
  json(`POST ${MESSAGES}`, { session_id: 's-1', item_id: 'i', after: 1 })
  json(`PUT ${BASE}/approval`, APPROVED)
  json(`POST ${BASE}/revisions`, REVISED)
})
afterEach(() => {
  cleanup()
  router?.dispose()
  localStorage.clear()
  handlers.clear()
  fetchMock.mockClear()
})

it('承認すると、読んだ版を添えて記録し、統括の会話には「続き: <名前>」だけを送る', async () => {
  await open()
  await press('承認する')
  expect(bodies('PUT', `${BASE}/approval`)).toEqual([{ requirements_rev: 'rev-1' }])
  expect(bodies('POST', MESSAGES)).toMatchObject([{ message: '続き: cart' }])
  expect(within(bar()).getByText('要件を承認しました')).toBeVisible()
  expect(within(bar()).getByRole('status')).toHaveTextContent('「カートを作る」に通知しました。')
  expect(screen.queryByRole('button', { name: '承認する' })).toBeNull()
  expect(screen.getByRole('list', { name: '進み具合' })).toHaveTextContent('要件 済')
  // 書いたあとも、開いている本文は取り直さない
  expect(count(DOCUMENT)).toBe(1)
})

it('時間がたっても、会話の作業が終わっても、開いている本文は差し替えない', async () => {
  vi.useFakeTimers()
  try {
    let running = true
    handlers.set('GET /api/projects/alpha/running', () => Response.json({ running }))
    await open()
    expect(screen.getByText('要件の本文')).toBeVisible()
    // 会話が書類を直して、作業を終えた
    json(`GET ${DOCUMENT}`, { name: 'requirements.md', text: '直した本文' })
    json(`GET ${BASE}`, detail({ requirements_rev: 'rev-2' }))
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    running = false
    await act(async () => { await vi.advanceTimersByTimeAsync(600_000) })
    // ほかの窓から戻ってきたとき
    await act(async () => {
      window.dispatchEvent(new Event('focus'))
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.advanceTimersByTimeAsync(60_000)
    })
    expect(screen.getByText('要件の本文')).toBeVisible()
    expect(screen.queryByText('直した本文')).toBeNull()
    expect(count(DOCUMENT)).toBe(1)
    // 開き直すと、直した本文になる
    cleanup()
    await open()
    expect(screen.getByText('直した本文')).toBeVisible()
  } finally {
    vi.useRealTimers()
  }
})

it('ほかの会話には、承認したことと記録の場所を書いた文を送る', async () => {
  json(`GET ${BASE}/owner`, owner({ orchestrating: false }))
  await open()
  await press('承認する')
  expect(bodies('POST', MESSAGES)).toMatchObject([{
    message: '画面で、.kiro/specs/cart/requirements.md の要件を承認しました。'
      + '承認は .kiro/specs/cart/spec.json に記録しました。続きを進めてください。',
  }])
})

it('進めている会話を引き終わる前に承認しても、引けたら 1 回だけ送る', async () => {
  let answer: (response: Response) => void = () => {}
  handlers.set(`GET ${BASE}/owner`, () => new Promise<Response>((resolve) => { answer = resolve }))
  await open()
  await press('承認する')
  expect(within(bar()).getByRole('status')).toHaveTextContent('会話に通知しています…')
  expect(bodies('POST', MESSAGES)).toEqual([])
  await act(async () => { answer(Response.json(owner())) })
  await act(async () => {})
  expect(bodies('POST', MESSAGES)).toMatchObject([{ message: '続き: cart' }])
})

it('会話に送れなかったら記録は残っていることを伝え、会話を引き直してもう一度通知できる', async () => {
  json(`POST ${MESSAGES}`, { detail: 'down' }, 500)
  await open()
  await press('承認する')
  expect(within(bar()).getByRole('status')).toHaveTextContent('記録しました。会話には通知できませんでした。')
  json(`GET ${BASE}/owner`, owner({ agent: 's-2', name: '新しい会話' }))
  json('GET /api/sessions/s-2/model', { model: 'opus', effort: 'high' })
  json('POST /api/sessions/s-2/messages', { session_id: 's-2', item_id: 'i', after: 1 })
  await press('もう一度通知する')
  expect(bodies('POST', '/api/sessions/s-2/messages')).toMatchObject([{ message: '続き: cart' }])
  expect(within(bar()).getByRole('status')).toHaveTextContent('「新しい会話」に通知しました。')
  expect(screen.queryByRole('button', { name: 'もう一度通知する' })).toBeNull()
  expect(bodies('PUT', `${BASE}/approval`)).toHaveLength(1)
})

it('進めている会話を引けなかったときも、もう一度通知できる', async () => {
  json(`GET ${BASE}/owner`, { detail: 'down' }, 500)
  await open()
  await press('承認する')
  expect(within(bar()).getByRole('status')).toHaveTextContent('会話には通知できませんでした。')
  json(`GET ${BASE}/owner`, owner())
  await press('もう一度通知する')
  expect(bodies('POST', MESSAGES)).toHaveLength(1)
})

it.each([
  { state: '無い', given: { owner: null } }, { state: '終了している', given: owner({ ended: true }) },
])('進めている会話が$stateときも承認でき、通知する会話が無いと出す', async ({ given }) => {
  json(`GET ${BASE}/owner`, given)
  await open()
  await press('承認する')
  expect(within(bar()).getByRole('status')).toHaveTextContent('記録しました。通知する会話がありません。')
  expect(screen.queryByRole('button', { name: 'もう一度通知する' })).toBeNull()
  expect(bodies('POST', MESSAGES)).toEqual([])
})

it('修正点を書いて送ると、依頼を記録し、依頼の文を操作の代わりに出す', async () => {
  json(`GET ${BASE}/owner`, owner({ orchestrating: false }))
  await open()
  await press('修正を依頼')
  expect(button('依頼を送る')).toBeDisabled()
  write('  \n')
  expect(button('依頼を送る')).toBeDisabled()
  write('要件 2 を直す。\n要件 3 も。')
  await press('依頼を送る')
  expect(bodies('POST', `${BASE}/revisions`)).toEqual([{ requirements_rev: 'rev-1', text: '要件 2 を直す。\n要件 3 も。' }])
  const [{ message }] = bodies('POST', MESSAGES) as { message: string }[]
  expect(message).toContain(FILE)
  expect(message).toContain('「対処済」')
  expect(within(bar()).getByText('修正を依頼しました')).toBeVisible()
  expect(within(bar()).getByText(/要件 2 を直す。/)).toHaveTextContent('要件 3 も。')
  expect(screen.queryByRole('button', { name: /承認する|修正を依頼/ })).toBeNull()
})

it('修正の依頼をやめると、送らずに元の操作に戻る', async () => {
  await open()
  await press('修正を依頼')
  write('x')
  await press('キャンセル')
  expect(button('承認する')).toBeEnabled()
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(bodies('POST', `${BASE}/revisions`)).toEqual([])
})

it('修正の依頼を読めないときは、そのこととファイルの名前を出す', async () => {
  json(`GET ${BASE}`, detail({ waits: NO_WAITS, revision: { id: 'RR-01', file: FILE, text: null } }))
  await open()
  expect(within(bar()).getByText(`修正の依頼を読み込めません: ${FILE}`)).toBeVisible()
  expect(screen.queryByRole('button', { name: '承認する' })).toBeNull()
})

it('ほかの書類では、操作の代わりに、承認を待っていることと要件へのリンクを出す', async () => {
  await open('brief.md')
  expect(screen.getByText('要件の承認を待っています')).toBeVisible()
  expect(screen.queryByRole('button', { name: '承認する' })).toBeNull()
  await act(async () => { fireEvent.click(screen.getByRole('link', { name: '要件を開く' })) })
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/cart/requirements.md')
  expect(button('承認する')).toBeVisible()
})

it('承認待ちでも依頼の途中でもなければ、承認の欄を出さない', async () => {
  json(`GET ${BASE}`, detail({ waits: NO_WAITS }))
  await open()
  expect(screen.queryByRole('group', { name: '要件の承認' })).toBeNull()
  expect(screen.queryByText(/承認を待って/)).toBeNull()
})

it('要件が変わっていたら読み直しを促し、読み直しても書きかけの修正点を残す', async () => {
  json(`POST ${BASE}/revisions`, { detail: 'changed' }, 409)
  await open()
  await press('修正を依頼')
  write('書きかけ')
  await press('依頼を送る')
  expect(screen.getByRole('alert')).toHaveTextContent('要件が更新されました')
  expect(screen.getByRole('textbox', { name: '要件の修正点' })).toHaveValue('書きかけ')
  expect(bodies('POST', MESSAGES)).toEqual([])
  json(`GET ${BASE}`, detail({ requirements_rev: 'rev-2' }))
  json(`GET ${DOCUMENT}`, { name: 'requirements.md', text: '新しい本文' })
  json(`POST ${BASE}/revisions`, REVISED)
  await press('再読み込み')
  expect(screen.getByText('新しい本文')).toBeVisible()
  expect(screen.queryByRole('alert')).toBeNull()
  await press('依頼を送る')
  expect(bodies('POST', `${BASE}/revisions`).at(-1)).toEqual({ requirements_rev: 'rev-2', text: '書きかけ' })
})

it('承認を待っていないと断られたら、読み直しを促す', async () => {
  json(`PUT ${BASE}/approval`, { detail: 'not_waiting' }, 409)
  await open()
  await press('承認する')
  expect(screen.getByRole('alert')).toHaveTextContent('要件の承認を待っていません')
  expect(button('再読み込み')).toBeVisible()
})

it('書き込みに失敗したら、記録できなかったことを出し、もう一度押せる', async () => {
  json(`PUT ${BASE}/approval`, { detail: 'boom' }, 500)
  await open()
  await press('承認する')
  expect(screen.getByRole('alert')).toHaveTextContent('記録できませんでした')
  expect(button('承認する')).toBeEnabled()
  expect(bodies('POST', MESSAGES)).toEqual([])
})

const WORK = { session: 'a-1', title: 'j', worktree: true }

it('別のフォルダで作業中なら、承認の操作の代わりに、作業中のスペックへのリンクを出す', async () => {
  json(`GET ${BASE}`, detail({ work: WORK }))
  await open()
  expect(screen.getByRole('link', { name: '作業中のスペックを開く' })).toHaveAttribute('href', '/projects/alpha/specs/cart/requirements.md?agent=a-1')
  expect(screen.queryByRole('button', { name: '承認する' })).toBeNull()
})

it('別のフォルダで作業中なら、QA の回答欄の代わりに、作業中のスペックへのリンクを出す', async () => {
  json(`GET ${BASE}`, detail({ work: WORK, waits: NO_WAITS }))
  await open('qa')
  expect(screen.getByRole('link', { name: '作業中のスペックを開く' })).toHaveAttribute('href', '/projects/alpha/specs/cart/qa?agent=a-1')
})

it('開いたあとに作業の場所が変わっていたら、QA の回答も断られたあとに、作業中のスペックへのリンクを出す', async () => {
  json(`GET ${BASE}/qa`, { path: '.kiro/specs/cart/qa', interview: null, interview_problems: [], questions: [{
    kind: 'question', id: 'Q-01', title: '保存先', status: '未回答', select: null, background: '', question: 'どこに', why: '',
    choices: [], recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
  }] })
  json(`PUT ${BASE}/qa/answers/Q-01`, { detail: 'moved' }, 409)
  json('GET /api/projects/alpha/running', { running: false })
  await open('qa')
  json(`GET ${BASE}`, detail({ work: WORK }))
  fireEvent.change(screen.getByRole('textbox', { name: 'Q-01 の回答' }), { target: { value: '答え' } })
  await press('回答を送信')
  expect(screen.getByRole('link', { name: '作業中のスペックを開く' })).toHaveAttribute('href', '/projects/alpha/specs/cart/qa?agent=a-1')
  // 離れるときの保存が、次の試験に届かないように待つ
  cleanup()
  await waitForPass(() => expect(bodies('PUT', `${BASE}/qa/answers/Q-01`)).toHaveLength(2))
})

it('開いたあとに作業の場所が変わっていたら、断られたあとに、作業中のスペックへのリンクを出す', async () => {
  json(`PUT ${BASE}/approval`, { detail: 'moved' }, 409)
  await open()
  json(`GET ${BASE}`, detail({ work: WORK, requirements_rev: 'rev-9' }))
  await press('承認する')
  expect(within(screen.getByRole('alert')).getByRole('link', { name: '作業中のスペックを開く' }))
    .toHaveAttribute('href', '/projects/alpha/specs/cart/requirements.md?agent=a-1')
  // 読んでいない本文の版は取り込まない
  await press('承認する')
  expect(bodies('PUT', `${BASE}/approval`)).toEqual([{ requirements_rev: 'rev-1' }, { requirements_rev: 'rev-1' }])
})

it('作業用フォルダの写しを開いているときは、その写しに記録する', async () => {
  const query = '?agent=a-1'
  json(`GET ${BASE}${query}`, detail({ work: WORK }))
  json(`GET ${DOCUMENT}${query}`, { name: 'requirements.md', text: '写しの本文' })
  json(`GET ${BASE}/owner${query}`, owner())
  json('GET /api/sessions/a-1/info', { project: 'alpha', worktree: { path: '/w', branch: 'agent/a', exists: true }, ended: false, archived_at: null, blocked: null })
  json(`PUT ${BASE}/approval${query}`, APPROVED)
  await open('requirements.md', { query })
  await press('承認する')
  expect(bodies('PUT', `${BASE}/approval${query}`)).toHaveLength(1)
})

it('アーカイブは、確認してから行い、アーカイブ済みなら取り消せる', async () => {
  json(`PUT ${BASE}/archive`, detail({ waits: NO_WAITS, archived_at: '2026-12-22T09:00:00+00:00' }))
  await open()
  await press('アーカイブ')
  await press('キャンセル')
  expect(bodies('PUT', `${BASE}/archive`)).toEqual([])
  await press('アーカイブ')
  await press('アーカイブする')
  expect(bodies('PUT', `${BASE}/archive`)).toEqual([{ archived: true }])
  expect(screen.getByText('アーカイブ済み')).toBeVisible()
  expect(screen.queryByRole('group', { name: '要件の承認' })).toBeNull()
  json(`PUT ${BASE}/archive`, detail())
  await press('アーカイブを取り消す')
  expect(bodies('PUT', `${BASE}/archive`).at(-1)).toEqual({ archived: false })
  expect(button('アーカイブ')).toBeVisible()
  expect(button('承認する')).toBeVisible()
})

it('アーカイブを取り消すあいだに要件が変わっていたら、読んだ版で承認を送り、断られたら読み直しを促す', async () => {
  json(`GET ${BASE}`, detail({ waits: NO_WAITS, archived_at: '2026-12-22T09:00:00+00:00' }))
  json(`PUT ${BASE}/archive`, detail({ requirements_rev: 'rev-2' }))
  json(`PUT ${BASE}/approval`, { detail: 'changed' }, 409)
  await open()
  await press('アーカイブを取り消す')
  await press('承認する')
  expect(bodies('PUT', `${BASE}/approval`)).toEqual([{ requirements_rev: 'rev-1' }])
  expect(screen.getByRole('alert')).toHaveTextContent('要件が更新されました')
  json(`GET ${BASE}`, detail({ requirements_rev: 'rev-2' }))
  json(`PUT ${BASE}/approval`, APPROVED)
  await press('再読み込み')
  await press('承認する')
  expect(bodies('PUT', `${BASE}/approval`).at(-1)).toEqual({ requirements_rev: 'rev-2' })
})

it('アーカイブできない理由が返ったら、その文を出す', async () => {
  json(`PUT ${BASE}/archive`, { detail: 'spec.json がありません' }, 422)
  await open()
  await press('アーカイブ')
  await press('アーカイブする')
  expect(screen.getByRole('alert')).toHaveTextContent('spec.json がありません')
})

it('会話の仕組みが無い環境でも、承認とアーカイブができ、会話の部品を出さない', async () => {
  json(`PUT ${BASE}/archive`, detail({ waits: NO_WAITS, archived_at: '2026-12-22T09:00:00+00:00' }))
  await open('requirements.md', { Page: SpecPage })
  expect(screen.queryByText(/会話/)).toBeNull()
  await press('承認する')
  expect(within(bar()).getByText('要件を承認しました')).toBeVisible()
  expect(screen.queryByText(/会話|通知/)).toBeNull()
  await press('アーカイブ')
  await press('アーカイブする')
  expect(screen.getByText('アーカイブ済み')).toBeVisible()
  expect(fetchMock.mock.calls.filter(([url]) => !url.startsWith(BASE))).toEqual([])
  expect(count(`${BASE}/owner`)).toBe(0)
})
