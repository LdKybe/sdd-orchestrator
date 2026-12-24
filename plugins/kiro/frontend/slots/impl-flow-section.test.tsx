import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ProjectDetail } from '@/lib/api'
import { ImplFlowSection } from './impl-flow-section'
import { fetchRoutes, server } from '@/test/msw'

const project: ProjectDetail = { name: 'alpha', label: null, branch: 'main', sessions: [] }
const flow = { implementer: { value: 'main', source: 'default' }, review: { value: 'task', source: 'file' }, problems: [] }
const URL = '/api/plugins/kiro/projects/alpha/impl-flow'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string) => {
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})

async function open() {
  await act(async () => { render(<ImplFlowSection project={project} />) })
  await act(async () => {})
}

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  handlers.clear()
  fetchMock.mockClear()
})

it('「実装の進め方」の欄をファイルの今の値で出す', async () => {
  handlers.set(URL, () => Response.json(flow))
  await open()

  expect(screen.getByRole('heading', { level: 2, name: '実装の進め方' })).toBeVisible()
  expect(screen.getByRole('radio', { name: /小さなタスク/ })).toBeChecked()
})

it('読み込みの間と、読めなかったときは何も出さない', async () => {
  handlers.set(URL, () => new Promise<Response>(() => {}))
  await open()
  expect(screen.queryByRole('heading', { name: '実装の進め方' })).toBeNull()
  cleanup()

  handlers.set(URL, () => Response.json({ detail: 'boom' }, { status: 500 }))
  await open()
  expect(screen.queryByRole('heading', { name: '実装の進め方' })).toBeNull()
})
