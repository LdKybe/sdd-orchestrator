import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ProjectDetail } from '@/lib/api'
import { ProjectSummary } from './project-summary'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const project = (name: string): ProjectDetail => ({ name, label: null, branch: 'main', sessions: [] })
const spec = (name: string) => ({ name, phase: null, approvals: null, tasks: { state: 'none', done: 0, total: 0 }, updated_at: 1, change_size: null, archived_at: null })
const BASE = '/api/plugins/kiro/projects/alpha'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})
const json = (url: string, data: unknown) => handlers.set(url, () => Response.json(data))

let router: ReturnType<typeof createMemoryRouter>
async function open(name = 'alpha') {
  await act(async () => {
    router = createMemoryRouter([
      { path: '/projects/:project', element: <main><ProjectSummary project={project(name)} /></main> },
      { path: '/projects/:project/specs', element: <p>スペック一覧の画面</p> },
    ], { initialEntries: [`/projects/${encodeURIComponent(name)}`] })
    render(<RouterProvider router={router} />)
  })
  await act(async () => {})
}

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it('「スペック」の節にスペック一覧へのリンクと、アーカイブ済みを除いた件数、「steering」の節にファイルごとのリンクを、この順で出す', async () => {
  json(`${BASE}/specs`, { specs: [spec('web-spec-viewer'), { ...spec('done'), archived_at: '2026-12-22T09:00:00+00:00' }, spec('discovery-grilling-qa')] })
  json(`${BASE}/steering`, { files: [{ name: 'product.md', updated_at: 1 }, { name: 'tech.md', updated_at: 2 }] })
  await open()

  const main = screen.getByRole('main')
  expect(within(main).getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['スペック', 'steering'])
  const link = within(main).getByRole('link', { name: 'スペック 2 件' })
  expect(link).toHaveAttribute('href', '/projects/alpha/specs')
  const steering = within(main).getByRole('heading', { name: 'steering' }).closest('section')!
  expect(within(steering as HTMLElement).getAllByRole('link').map((l) => [l.textContent, l.getAttribute('href')])).toEqual([
    ['product.md', '/projects/alpha/steering/product.md'],
    ['tech.md', '/projects/alpha/steering/tech.md'],
  ])
  expect(within(main).queryByText('steering はありません')).toBeNull()
  await act(async () => { link.click() })
  expect(screen.getByText('スペック一覧の画面')).toBeVisible()
})

it('steering のファイルが 1 つも無いときは、無いことを示す文言を出す', async () => {
  json(`${BASE}/specs`, { specs: [] })
  json(`${BASE}/steering`, { files: [] })
  await open()

  expect(screen.getByRole('link', { name: 'スペック 0 件' })).toHaveAttribute('href', '/projects/alpha/specs')
  expect(screen.getByText('steering はありません')).toBeVisible()
})

it('スペックや steering が取れなくても、空として描く', async () => {
  handlers.set(`${BASE}/specs`, () => Response.json({ detail: 'boom' }, { status: 500 }))
  handlers.set(`${BASE}/steering`, () => Response.json({ detail: 'boom' }, { status: 500 }))
  await open()

  expect(screen.getByRole('link', { name: 'スペック 0 件' })).toBeVisible()
  expect(screen.getByText('steering はありません')).toBeVisible()
})

it('読み込みの間は見出しだけを出し、件数や「ありません」を先走って出さない', async () => {
  handlers.set(`${BASE}/specs`, () => new Promise<Response>(() => {}))
  handlers.set(`${BASE}/steering`, () => new Promise<Response>(() => {}))
  await open()

  expect(screen.getByRole('heading', { level: 2, name: 'スペック' })).toBeVisible()
  expect(screen.getByRole('heading', { level: 2, name: 'steering' })).toBeVisible()
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.queryByText('steering はありません')).toBeNull()
})

it('スペックと steering を同時に読み、中断の合図を渡す', async () => {
  json(`${BASE}/specs`, { specs: [] })
  json(`${BASE}/steering`, { files: [] })
  await open()

  for (const url of [`${BASE}/specs`, `${BASE}/steering`]) {
    const call = fetchMock.mock.calls.find(([u]) => u === url) as unknown as [string, RouteInit] | undefined
    expect(call?.[1]?.signal).toBeInstanceOf(AbortSignal)
  }
})
