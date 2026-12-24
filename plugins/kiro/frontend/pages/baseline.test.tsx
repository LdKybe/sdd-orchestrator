import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { BaselineFeature } from '../api'
import { BaselinePage, baselineLoader } from './baseline'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))
const feature = (name: string, title: string | null): BaselineFeature => ({ name, title, updated_at: 1_700_000_000 })
const LIST = 'GET /api/plugins/kiro/projects/alpha/baseline'

function Feature() {
  return <p>機能の画面 {useLocation().pathname}{useLocation().search}</p>
}

let router: ReturnType<typeof createMemoryRouter>
async function open(path: string) {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project/baseline', element: <BaselinePage />, loader: baselineLoader },
      { path: '/projects/:project/baseline/:feature', element: <Feature /> },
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

it('題「ドキュメント」と、機能の名前と題を並べる (1.1)', async () => {
  json(LIST, { features: [feature('agent-roles', 'エージェントの役割'), feature('web-chat', null)] })
  await open('/projects/alpha/baseline')

  expect(screen.getByRole('heading', { level: 1, name: 'ドキュメント' })).toBeVisible()
  const items = within(screen.getByRole('list')).getAllByRole('listitem')
  expect(items).toHaveLength(2)
  expect(items[0]).toHaveTextContent('agent-roles')
  expect(items[0]).toHaveTextContent('エージェントの役割')
  expect(items[1]).toHaveTextContent('web-chat')
})

it('行のリンクは機能の画面を指し、選ぶと移る (1.2)', async () => {
  json(LIST, { features: [feature('agent-roles', '役割'), feature('web-chat', 'チャット')] })
  await open('/projects/alpha/baseline')

  const links = within(screen.getByRole('list')).getAllByRole('link')
  expect(links.map((l) => l.getAttribute('href'))).toEqual([
    '/projects/alpha/baseline/agent-roles',
    '/projects/alpha/baseline/web-chat',
  ])
  await act(async () => { fireEvent.click(links[1]) })
  expect(screen.getByText('機能の画面 /projects/alpha/baseline/web-chat')).toBeVisible()
})

it('?agent= で開いたときは、その写しを読み、行のリンクに同じ ?agent= を付ける', async () => {
  json(`${LIST}?agent=a1`, { features: [feature('agent-roles', '役割')] })
  await open('/projects/alpha/baseline?agent=a1')

  expect(within(screen.getByRole('list')).getByRole('link')).toHaveAttribute(
    'href', '/projects/alpha/baseline/agent-roles?agent=a1',
  )
})

it('長い名前は折り返す形で出す (5.1)', async () => {
  const long = 'a-very-long-feature-name-that-does-not-fit-on-a-narrow-phone-screen-at-all'
  json(LIST, { features: [feature(long, null)] })
  await open('/projects/alpha/baseline')

  expect(screen.getByText(long)).toHaveClass('break-all')
})

it('書き換える操作 (ボタンや入力) を置かない (4.1)', async () => {
  json(LIST, { features: [feature('agent-roles', '役割')] })
  await open('/projects/alpha/baseline')

  expect(screen.queryAllByRole('button')).toHaveLength(0)
  expect(screen.queryAllByRole('textbox')).toHaveLength(0)
  expect(screen.queryAllByRole('checkbox')).toHaveLength(0)
  expect(fetchMock.mock.calls.every(([, init]) => (init?.method ?? 'GET') === 'GET')).toBe(true)
})

it('プロジェクトが無いとき、今の画面と同じ「見つかりません」を出す', async () => {
  handlers.set('GET /api/plugins/kiro/projects/nope/baseline', () => Response.json({ detail: 'Not found' }, { status: 404 }))
  await open('/projects/nope/baseline')

  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', '/projects/nope/specs')
})
