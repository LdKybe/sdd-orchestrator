import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, isRouteErrorResponse, RouterProvider, useRouteError } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { HttpError } from '@/lib/api'
import { SteeringPage, steeringLoader } from './steering'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))

const BASE = '/api/plugins/kiro/projects/alpha/steering'
/** 既定の steering: ファイル 3 つ (API が返す名前の順) */
function serveDefault() {
  json(`GET ${BASE}`, { files: [
    { name: 'product.md', updated_at: 1_700_000_000 },
    { name: 'structure.md', updated_at: 1_700_000_100 },
    { name: 'tech.md', updated_at: 1_700_000_200 },
  ] })
  json(`GET ${BASE}/product.md`, { name: 'product.md', text: '# プロダクト\n\nプロダクトの本文' })
  json(`GET ${BASE}/tech.md`, { name: 'tech.md', text: '# 技術\n\n| 項目 | 値 |\n| --- | --- |\n| 言語 | TypeScript |\n' })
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
      { path: '/projects/:project/steering/:name', element: <SteeringPage />, loader: steeringLoader, errorElement: <Failure /> },
    ], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
}

function expectNoWriteControls() {
  expect(screen.queryAllByRole('button')).toHaveLength(0)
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

it('指定したファイルの本文と、steering のファイルへのリンクを一覧の順に出し、書き換える操作は置かない', async () => {
  serveDefault()
  await open('/projects/alpha/steering/product.md')

  expect(screen.getByRole('heading', { level: 1, name: 'steering' })).toBeVisible()
  const links = within(screen.getByRole('navigation', { name: 'ドキュメント' })).getAllByRole('link')
  expect(links.map((l) => l.textContent)).toEqual(['product.md', 'structure.md', 'tech.md'])
  expect(links.map((l) => l.getAttribute('href'))).toEqual(
    ['product.md', 'structure.md', 'tech.md'].map((n) => `/projects/alpha/steering/${n}`))
  expect(links[0]).toHaveAttribute('aria-current', 'page')
  expect(links[1]).not.toHaveAttribute('aria-current')

  expect(screen.getByRole('heading', { level: 1, name: 'プロダクト' })).toBeVisible()
  expect(screen.getByText('プロダクトの本文')).toBeVisible()
  // 指定したファイルだけを読む
  expect(fetchMock.mock.calls.map(([url]) => url).sort()).toEqual([BASE, `${BASE}/product.md`])
  expectNoWriteControls()
})

it('ほかのファイルを選ぶと、そのファイルの本文に切り替わる', async () => {
  serveDefault()
  await open('/projects/alpha/steering/product.md')

  await act(async () => { screen.getByRole('link', { name: 'tech.md' }).click() })
  expect(screen.getByRole('link', { name: 'tech.md' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('link', { name: 'product.md' })).not.toHaveAttribute('aria-current')
  expect(screen.getByRole('heading', { level: 1, name: '技術' })).toBeVisible()
  expect(screen.getByRole('cell', { name: 'TypeScript' })).toBeVisible()
  expect(screen.queryByText('プロダクトの本文')).toBeNull()
  expectNoWriteControls()
})

it('指定したファイルが無いとき、画面の中に「見つかりません」と「スペック一覧に戻る」を出す', async () => {
  serveDefault()
  handlers.set(`GET ${BASE}/missing.md`, () => new Response('{"detail":"Not Found"}', { status: 404 }))
  await open('/projects/alpha/steering/missing.md')
  expect(screen.getByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', `/projects/alpha/specs`)
  expect(screen.queryByText(/失敗/)).toBeNull()
})
