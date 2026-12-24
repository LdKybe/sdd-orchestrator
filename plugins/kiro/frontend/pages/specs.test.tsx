import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, isRouteErrorResponse, RouterProvider, useLocation, useRouteError } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { SpecSummary } from '../api'
import { HttpError } from '@/lib/api'
import { formatUpdated } from '@/lib/format'
import { SpecsPage, specsLoader } from './specs'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))

const spec = (overrides: Partial<SpecSummary>): SpecSummary => ({
  name: 'web-spec-viewer',
  phase: 'design-generated',
  approvals: { requirements: true, design: false, tasks: false },
  tasks: { state: 'counted', done: 12, total: 26 },
  updated_at: 1_700_000_000,
  change_size: null,
  work: null,
  waits: { approval: false, questions: [] },
  archived_at: null,
  ...overrides,
})

function Doc() {
  return <p>書類の画面 {useLocation().pathname}</p>
}
function Failure() {
  const error = useRouteError()
  const status = error instanceof HttpError ? error.status : isRouteErrorResponse(error) ? error.status : 'other'
  return <p>失敗 {status}</p>
}

// このページだけの仮のルート。ルートへの登録は router.tsx で行う
let router: ReturnType<typeof createMemoryRouter>
async function open(path: string) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/specs', element: <SpecsPage />, loader: specsLoader, errorElement: <Failure /> },
      { path: '/projects/:project/specs/:spec', element: <Doc /> },
    ], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
}

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it('スペックを受け取った順に、名前と進み具合を出す', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'web-spec-viewer', updated_at: 1_700_000_200 }),
    spec({ name: 'discovery-grilling-qa', phase: null, approvals: null, tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1_700_000_100 }),
  ] })
  await open('/projects/alpha/specs')

  expect(screen.getByRole('heading', { level: 1, name: 'スペック' })).toBeVisible()
  const links = within(screen.getAllByRole('list')[0]).getAllByRole('link')
  expect(links.map((l) => l.getAttribute('href'))).toEqual([
    '/projects/alpha/specs/web-spec-viewer',
    '/projects/alpha/specs/discovery-grilling-qa',
  ])
  const first = within(links[0])
  expect(first.getByText('web-spec-viewer')).toBeVisible()
  expect(links[0]).toHaveTextContent('段階 設計')
  expect(links[0]).toHaveTextContent('承認 要件 済 設計 未 タスク 未')
  expect(links[0]).toHaveTextContent('タスク 12 / 26')
  expect(links[0]).toHaveTextContent(`更新 ${formatUpdated(1_700_000_200)}`)
  expect(links[1]).toHaveTextContent('段階 不明')
  expect(links[1]).toHaveTextContent('承認 要件 不明 設計 不明 タスク 不明')
  expect(links[1]).toHaveTextContent('タスクなし')
  // 書き換える操作は置かない
  expect(screen.queryAllByRole('button')).toHaveLength(0)
  expect(screen.queryAllByRole('checkbox')).toHaveLength(0)
  expect(screen.queryAllByRole('textbox')).toHaveLength(0)
})

it('スペックの行を選ぶと、そのスペックの書類の画面に移る', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [spec({ name: 'web-spec-viewer' })] })
  await open('/projects/alpha/specs')
  await act(async () => { fireEvent.click(screen.getByRole('link', { name: /web-spec-viewer/ })) })
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/web-spec-viewer')
  expect(screen.getByText('書類の画面 /projects/alpha/specs/web-spec-viewer')).toBeVisible()
})

it('スペックが 1 つも無いとき、無いことを示す文言を出す', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [] })
  await open('/projects/alpha/specs')
  expect(screen.getByText('スペックはありません')).toBeVisible()
  // スペックの行のリンクは無い (見出しの行の「ドキュメント」と、一覧の切り替えだけ)
  expect(screen.getAllByRole('link').map((l) => l.textContent)).toEqual(['ドキュメント', '進行中', 'アーカイブ済み'])
})

it('プロジェクトが無いとき、画面の中に「見つかりません」と「スペック一覧に戻る」を出す', async () => {
  handlers.set('GET /api/plugins/kiro/projects/nope/specs', () => new Response('{"detail":"Not Found"}', { status: 404 }))
  await open('/projects/nope/specs')
  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', `/projects/nope/specs`)
  expect(screen.queryByText(/失敗/)).toBeNull()
})

it('404 でない失敗は、画面で受け止めずに投げる', async () => {
  handlers.set('GET /api/plugins/kiro/projects/alpha/specs', () => new Response('{"detail":"boom"}', { status: 500 }))
  await open('/projects/alpha/specs')
  expect(screen.getByText('失敗 500')).toBeVisible()
})

// --- 作業中の行 (進めている会話が終了していないスペック) ----------

it('作業中の行に「作業中」と、進めている会話の題を出し、本体の行には出さない', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'spec-list-worktrees', work: { session: 'agent-1', title: '一覧を直したい', worktree: true } }),
    spec({ name: 'cart', work: { session: 's-2', title: '(無題)', worktree: false } }),
    spec({ name: 'web-spec-viewer' }),
  ] })
  await open('/projects/alpha/specs')
  const links = within(screen.getAllByRole('list')[0]).getAllByRole('link')
  expect(within(links[0]).getByText('作業中 · 一覧を直したい')).toBeVisible()
  expect(within(links[1]).getByText('作業中 · (無題)')).toBeVisible()
  expect(links[2]).not.toHaveTextContent('作業中')
})

it('会話の作業用フォルダから読んだ作業中の行のリンクには会話の指定を付け、本体の行には付けない', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'demo', work: { session: 'agent-1', title: '一覧を直したい', worktree: true } }),
    spec({ name: 'main-only' }),
  ] })
  await open('/projects/alpha/specs')
  expect(within(screen.getAllByRole('list')[0]).getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual([
    '/projects/alpha/specs/demo?agent=agent-1',
    '/projects/alpha/specs/main-only',
  ])
  await act(async () => fireEvent.click(within(screen.getAllByRole('list')[0]).getAllByRole('link')[0]))
  expect(screen.getByText('書類の画面 /projects/alpha/specs/demo')).toBeVisible()
  expect(router.state.location.search).toBe('?agent=agent-1')
})

it('作業用フォルダの無い会話の作業中の行は、印は出すが、リンクには指定を付けず本体を開く', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'demo', work: { session: 'agent-1', title: '一覧を直したい', worktree: false } }),
  ] })
  await open('/projects/alpha/specs')
  const [link] = within(screen.getAllByRole('list')[0]).getAllByRole('link')
  expect(link).toHaveAttribute('href', '/projects/alpha/specs/demo')
  expect(within(link).getByText('作業中 · 一覧を直したい')).toBeVisible()
})

it('見出しの行に、ドキュメントの一覧へのリンクを短い名前で置く (1.3、1.4)', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [spec({ name: 'web-spec-viewer' })] })
  await open('/projects/alpha/specs')

  const heading = screen.getByRole('heading', { level: 1, name: 'スペック' })
  const link = screen.getByRole('link', { name: 'ドキュメント' })
  expect(link).toHaveAttribute('href', '/projects/alpha/baseline')
  // 見出しと同じ行にあり、一覧の行には入らない
  expect(heading.parentElement).toContainElement(link)
  expect(within(screen.getAllByRole('list')[0]).queryByRole('link', { name: 'ドキュメント' })).toBeNull()
  // 文章ではなく短い名前
  expect(link.textContent!.length).toBeLessThanOrEqual(6)
})

// --- 待ちとアーカイブ ----------

it('承認待ちと回答待ちを、待っている行にだけ出す', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'approval', waits: { approval: true, questions: [] } }),
    spec({ name: 'answer', waits: { approval: false, questions: ['Q-01', 'Q-02'] } }),
    spec({ name: 'both', waits: { approval: true, questions: ['Q-01'] } }),
    spec({ name: 'quiet' }),
  ] })
  await open('/projects/alpha/specs')
  const waits = ['approval', 'answer', 'both', 'quiet'].map((name) => {
    const row = within(screen.getByRole('link', { name: new RegExp(`^${name}`) }))
    return ['承認待ち', '回答待ち'].filter((label) => row.queryByText(label))
  })
  expect(waits).toEqual([['承認待ち'], ['回答待ち'], ['承認待ち', '回答待ち'], []])
})

it('更新の古い承認待ちと回答待ちが先にある応答を、その順のまま出し、アーカイブ済みは混ぜない', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'answer', updated_at: 1_700_000_200, waits: { approval: false, questions: ['Q-01'] } }),
    spec({ name: 'approval', updated_at: 1_700_000_100, waits: { approval: true, questions: [] } }),
    spec({ name: 'quiet-new', updated_at: 1_700_000_400 }),
    spec({ name: 'done', updated_at: 1_700_000_350, archived_at: '2026-12-22T09:00:00+00:00' }),
    spec({ name: 'quiet-old', updated_at: 1_700_000_300 }),
  ] })
  await open('/projects/alpha/specs')
  const links = within(screen.getAllByRole('list')[0]).getAllByRole('link')
  expect(links.map((link) => link.getAttribute('href'))).toEqual([
    '/projects/alpha/specs/answer',
    '/projects/alpha/specs/approval',
    '/projects/alpha/specs/quiet-new',
    '/projects/alpha/specs/quiet-old',
  ])
})

it('はじめは進行中のスペックだけを出し、「アーカイブ済み」に切り替えると済んだ物だけを出す', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [
    spec({ name: 'cart' }), spec({ name: 'done', archived_at: '2026-12-22T09:00:00+00:00' }), spec({ name: 'shop' }),
  ] })
  await open('/projects/alpha/specs')
  const names = () => within(screen.getAllByRole('list')[0]).getAllByRole('link').map((link) => link.getAttribute('href'))
  const view = (name: string) => within(screen.getByRole('navigation', { name: '表示するスペック' })).getByRole('link', { name })
  expect(names()).toEqual(['/projects/alpha/specs/cart', '/projects/alpha/specs/shop'])
  expect(view('進行中')).toHaveAttribute('aria-current', 'page')

  await act(async () => { fireEvent.click(view('アーカイブ済み')) })
  expect(router.state.location.search).toBe('?view=archived')
  expect(names()).toEqual(['/projects/alpha/specs/done'])
  expect(view('アーカイブ済み')).toHaveAttribute('aria-current', 'page')
  expect(view('進行中')).not.toHaveAttribute('aria-current')
})

it('アーカイブ済みのスペックが無いとき、無いことを示す文言を出す', async () => {
  json('GET /api/plugins/kiro/projects/alpha/specs', { specs: [spec({ name: 'cart' })] })
  await open('/projects/alpha/specs?view=archived')
  expect(screen.getByText('アーカイブ済みのスペックはありません')).toBeVisible()
})
