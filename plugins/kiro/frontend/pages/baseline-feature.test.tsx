import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, isRouteErrorResponse, RouterProvider, useLocation, useRouteError } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { BaselineDetail } from '../api'
import { HttpError } from '@/lib/api'
import { withWebChat } from '../host/web-chat'
import { BaselineFeaturePage, baselineFeatureLoader } from './baseline-feature'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))
const notFound = (key: string) => handlers.set(key, () => Response.json({ detail: 'Not found' }, { status: 404 }))

const BASE = '/api/plugins/kiro/projects/alpha/baseline/agent-roles'
const detail = (overrides: Partial<BaselineDetail> = {}): BaselineDetail => ({
  name: 'agent-roles',
  title: 'エージェントの役割',
  updated_at: 1_700_000_000,
  documents: ['requirements.md', 'design.md'],
  changes: [
    { revision: 2, spec: 'role-limits', seeded_from: [] },
    { revision: 1, spec: 'spec-as-change', seeded_from: ['agent-roles-v1', 'agent-handoff'] },
  ],
  ...overrides,
})
function serve(query = '') {
  json(`GET ${BASE}${query}`, detail())
  json(`GET ${BASE}/documents/requirements.md${query}`, { name: 'requirements.md', text: '# 要件\n\n要件の本文' })
  json(`GET ${BASE}/documents/design.md${query}`, { name: 'design.md', text: '# 役割\n\n設計の本文' })
}

function Spec() {
  const location = useLocation()
  return <p>スペックの画面 {location.pathname}{location.search}</p>
}
function Failure() {
  const error = useRouteError()
  const status = error instanceof HttpError ? error.status : isRouteErrorResponse(error) ? error.status : 'other'
  return <p>失敗 {status}</p>
}

const Page = withWebChat(BaselineFeaturePage)
let router: ReturnType<typeof createMemoryRouter>
async function open(path: string) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/baseline/:feature', Component: Page, loader: baselineFeatureLoader, errorElement: <Failure /> },
      { path: '/projects/:project/baseline/:feature/:doc', Component: Page, loader: baselineFeatureLoader, errorElement: <Failure /> },
      { path: '/projects/:project/specs/:spec', element: <Spec /> },
    ], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
}

const changes = () => within(screen.getByRole('region', { name: '変更したスペック' }))

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it('開くと、見出しに機能の名前と題を出し、要件の本文を出す (2.1)', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')

  expect(screen.getByRole('heading', { level: 1, name: 'agent-roles' })).toBeVisible()
  expect(screen.getByText('エージェントの役割')).toBeVisible()
  expect(screen.getByText('要件の本文')).toBeVisible()
  const nav = within(screen.getByRole('navigation', { name: 'ドキュメント' }))
  expect(nav.getByRole('link', { name: '要件' })).toHaveAttribute('aria-current', 'page')
  expect(nav.getByRole('link', { name: '設計' })).toHaveAttribute('href', '/projects/alpha/baseline/agent-roles/design.md')
})

it('「設計」を選ぶと、設計書の本文を出す (2.2)', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')
  await act(async () => { fireEvent.click(screen.getByRole('link', { name: '設計' })) })

  expect(await screen.findByText('設計の本文')).toBeVisible()
  expect(screen.queryByText('要件の本文')).toBeNull()
  expect(screen.getByRole('link', { name: '設計' })).toHaveAttribute('aria-current', 'page')
})

it('書類の指定が無く要件が無ければ、先頭の書類 (設計) を出す', async () => {
  json(`GET ${BASE}`, detail({ documents: ['design.md'] }))
  json(`GET ${BASE}/documents/design.md`, { name: 'design.md', text: '# 役割\n\n設計の本文' })
  await open('/projects/alpha/baseline/agent-roles')

  expect(screen.getByText('設計の本文')).toBeVisible()
  expect(screen.queryByRole('link', { name: '要件' })).toBeNull()
})

it('変えたスペックを回の新しい順に並べ、まとめた元を添える (3.1)', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')

  const items = changes().getAllByRole('listitem')
  expect(items[0]).toHaveTextContent('2')
  expect(items[0]).toHaveTextContent('role-limits')
  expect(items[0]).not.toHaveTextContent('まとめた元')
  expect(items[1]).toHaveTextContent('1')
  expect(items[1]).toHaveTextContent('spec-as-change')
  expect(items[1]).toHaveTextContent('まとめた元')
  expect(changes().getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual([
    '/projects/alpha/specs/role-limits',
    '/projects/alpha/specs/spec-as-change',
    '/projects/alpha/specs/agent-roles-v1',
    '/projects/alpha/specs/agent-handoff',
  ])
})

it('変えたスペックを選ぶと、そのスペックの画面に移る (3.2)', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')
  await act(async () => { fireEvent.click(changes().getByRole('link', { name: 'role-limits' })) })

  expect(screen.getByText('スペックの画面 /projects/alpha/specs/role-limits')).toBeVisible()
})

it('変えたスペックが無ければ、節を出さない', async () => {
  serve()
  json(`GET ${BASE}`, detail({ changes: [] }))
  await open('/projects/alpha/baseline/agent-roles')

  expect(screen.getByText('要件の本文')).toBeVisible()
  expect(screen.queryByRole('region', { name: '変更したスペック' })).toBeNull()
})

it('?agent= で開いたとき、写しの知らせを出し、切り替えとスペックのリンクに同じ ?agent= を付ける (3.6)', async () => {
  const q = '?agent=a1'
  serve(q)
  json('GET /api/sessions/a1/info', { project: 'alpha', worktree: { path: '/w/alpha/a1', branch: 'agent/a1', exists: true }, ended: false, archived_at: null, blocked: null })
  await open(`/projects/alpha/baseline/agent-roles${q}`)

  expect(screen.getByText('要件の本文')).toBeVisible()
  expect(screen.getByText('agent/a1').closest('p')).toHaveTextContent('ブランチ agent/a1 のコピーです')
  expect(screen.getByRole('link', { name: '設計' })).toHaveAttribute('href', `/projects/alpha/baseline/agent-roles/design.md${q}`)
  for (const link of changes().getAllByRole('link')) expect(link.getAttribute('href')).toMatch(/\?agent=a1$/)
  await act(async () => { fireEvent.click(changes().getByRole('link', { name: 'role-limits' })) })
  expect(screen.getByText(`スペックの画面 /projects/alpha/specs/role-limits${q}`)).toBeVisible()
})

it('エージェントのブランチが取れなくても、名前なしの知らせを出して本文を出す', async () => {
  const q = '?agent=a1'
  serve(q)
  notFound('GET /api/sessions/a1/info')
  await open(`/projects/alpha/baseline/agent-roles${q}`)

  expect(screen.getByText('要件の本文')).toBeVisible()
  expect(screen.getByText('エージェントのワークツリーのコピーです')).toBeVisible()
})

it('?agent= が無ければ、写しの知らせを出さない', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')
  expect(screen.queryByText(/のコピーです/)).toBeNull()
})

it('書き換える操作を置かない (4.1)', async () => {
  serve()
  await open('/projects/alpha/baseline/agent-roles')

  expect(screen.queryAllByRole('button')).toHaveLength(0)
  expect(screen.queryAllByRole('textbox')).toHaveLength(0)
  for (const box of screen.queryAllByRole('checkbox')) expect(box).toBeDisabled()
  expect(fetchMock.mock.calls.every(([, init]) => (init?.method ?? 'GET') === 'GET')).toBe(true)
})

it('指定の書類が無ければ「見つかりません」を出す', async () => {
  json(`GET ${BASE}`, detail({ documents: ['requirements.md'] }))
  await open('/projects/alpha/baseline/agent-roles/design.md')

  expect(screen.getByText('見つかりません')).toBeVisible()
  // 一覧に無い書類は本文を取りに行かない
  expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/documents/'))).toBe(false)
})

it('機能が無ければ「見つかりません」を出す', async () => {
  notFound(`GET ${BASE}`)
  await open('/projects/alpha/baseline/agent-roles')
  expect(screen.getByText('見つかりません')).toBeVisible()
})

it('404 でない失敗は、画面で受け止めずに投げる', async () => {
  handlers.set(`GET ${BASE}`, () => Response.json({ detail: 'boom' }, { status: 500 }))
  await open('/projects/alpha/baseline/agent-roles')
  expect(screen.getByText('失敗 500')).toBeVisible()
})
