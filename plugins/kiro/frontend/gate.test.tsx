import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ProjectPlugins } from '@/lib/api'
import { buildRegistry } from '@/plugin-host/registry'
import { pluginRoutes } from '@/plugin-host/routes'
import { resetPlugins } from '@/plugin-host/state'
import { RootLayout } from '@/routes/root'
import manifest from '../plugin.json'
import plugin from './index'
import { fetchRoutes, server } from '@/test/msw'

// 本物の宣言とコードを、プラグインの仕組みの門 (plugin-host の道筋) に通して確かめる。
// vitest の @plugins は見本を指すので、ここで取り込みを組み立てる
const registry = buildRegistry({ '/kiro/plugin.json': manifest }, { '/kiro/frontend/index.tsx': { default: plugin } })

const page = (id: string, path: string, title: string) => ({ plugin: 'kiro', kind: 'page' as const, id, path, title })
const visible: ProjectPlugins = {
  plugins: [{ name: 'kiro', version: '1.0.0', label: 'スペック管理(kiro)', description: '', enabled: true }],
  visible: [
    { plugin: 'kiro', kind: 'sidebar', id: 'documents', label: 'ドキュメント', page: 'baseline', path: 'baseline' },
    { plugin: 'kiro', kind: 'sidebar', id: 'specs', label: 'スペック', page: 'specs', path: 'specs' },
    { plugin: 'kiro', kind: 'sidebar', id: 'qa', label: 'QA', page: 'qa', path: 'qa' },
    page('specs', 'specs', 'スペック'),
    page('spec', 'specs/:spec', 'スペック'),
    page('spec-doc', 'specs/:spec/:doc', 'スペック'),
    page('qa', 'qa', 'QA'),
    page('qa-spec', 'qa/:spec', 'QA'),
    page('steering', 'steering/:name', 'ステアリング'),
    page('baseline', 'baseline', 'ドキュメント'),
    page('baseline-feature', 'baseline/:feature', 'ドキュメント'),
    page('baseline-doc', 'baseline/:feature/:doc', 'ドキュメント'),
  ],
}

const BASE = '/api/plugins/kiro/projects/alpha'
const notFound = () => Response.json({ detail: 'Not Found' }, { status: 404 })
const handlers = new Map<string, () => Response>()
const fetchMock = vi.fn(async (url: string) => {
  if (url === '/api/health') return Response.json({ version: 'abc' })
  if (url === '/api/runs') return Response.json({})
  const handler = handlers.get(url)
  if (!handler) throw Error(`想定外のリクエスト ${url}`)
  return handler()
})

let router: ReturnType<typeof createMemoryRouter>
async function open(path: string) {
  await act(async () => {
    router = createMemoryRouter([{
      path: '/',
      element: <RootLayout />,
      loader: () => ({ sessions: [], labels: { alpha: 'アルファ' } }),
      errorElement: <p>本体のエラーの表示</p>,
      children: pluginRoutes(registry),
    }], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
  await act(async () => {})
}

const crumbs = () => within(screen.getByRole('navigation', { name: 'いまの場所' }))
const spec = {
  name: 'shop-cart', phase: 'tasks-generated', approvals: { requirements: true, design: true, tasks: true },
  tasks: { state: 'counted', done: 1, total: 2 }, updated_at: 1_700_000_000, change_size: null, documents: ['requirements.md'],
  waits: { approval: false, questions: [] }, archived_at: null, requirements_rev: 'r', revision: null,
  baseline_reflected: [],
}

beforeEach(() => {
  resetPlugins()
  server.use(fetchRoutes(fetchMock))
  handlers.set('/api/projects/alpha/plugins', () => Response.json(visible))
})
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it('宣言とコードが突き合わせに通り、サイドバーの「ドキュメント」「スペック」「QA」と 9 つの画面を出す', () => {
  expect(registry.rejected).toEqual([])
  expect(registry.pages.map((p) => [p.id, p.path, p.title])).toEqual([
    ['specs', 'specs', 'スペック'],
    ['spec', 'specs/:spec', 'スペック'],
    ['spec-doc', 'specs/:spec/:doc', 'スペック'],
    ['qa', 'qa', 'QA'],
    ['qa-spec', 'qa/:spec', 'QA'],
    ['steering', 'steering/:name', 'ステアリング'],
    ['baseline', 'baseline', 'ドキュメント'],
    ['baseline-feature', 'baseline/:feature', 'ドキュメント'],
    ['baseline-doc', 'baseline/:feature/:doc', 'ドキュメント'],
  ])
  expect(manifest.contributes.sidebar).toEqual([
    { id: 'documents', label: 'ドキュメント', page: 'baseline' },
    { id: 'specs', label: 'スペック', page: 'specs' },
    { id: 'qa', label: 'QA', page: 'qa' },
  ])
})

it('プロジェクトの画面の口に部品を 1 つ、設定の画面の口に実装の進め方と Lean の 2 つ、会話の画面の口に QA のボタン (横のパネルは無し)、始める画面の口に統括を出す', () => {
  expect([...registry.sections.keys()]).toEqual(['kiro/summary', 'kiro/impl-flow', 'kiro/lean'])
  expect([...registry.chatPanels.keys()]).toEqual(['kiro/qa'])
  expect(registry.chatPanels.get('kiro/qa')).not.toHaveProperty('Panel')
  expect(registry.starts.get('kiro/orchestration')).toMatchObject({ opening: '/kiro:orchestration', worktree: true })
  expect(manifest.contributes.slots).toEqual([
    { id: 'summary', slot: 'project.sections' },
    { id: 'impl-flow', slot: 'project-settings.sections' },
    { id: 'lean', slot: 'project-settings.sections' },
    { id: 'qa', slot: 'chat.panel', label: 'QA' },
    { id: 'orchestration', slot: 'chat.start', label: '統括を開始' },
  ])
})

it('スペックの一覧が今の URL で開き、サイドバーに「スペック」が 1 つだけ出て、パンくずが「プロジェクト / スペック」になる', async () => {
  handlers.set(`${BASE}/specs`, () => Response.json({ specs: [spec] }))
  await open('/projects/alpha/specs')

  expect(await screen.findByRole('heading', { level: 1, name: 'スペック' })).toBeVisible()
  expect(screen.getAllByRole('link', { name: 'スペック' }).filter((a) => a.getAttribute('href') === '/projects/alpha/specs'))
    .toHaveLength(1)
  expect(crumbs().getByRole('link', { name: 'アルファ' })).toHaveAttribute('href', '/projects/alpha')
  expect(crumbs().getByText('スペック')).toBeInTheDocument()
})

it('スペックの画面のパンくずは「プロジェクト / スペック / 名前」で、「スペック」は一覧へのリンク', async () => {
  handlers.set(`${BASE}/specs/shop-cart`, () => Response.json(spec))
  handlers.set(`${BASE}/specs/shop-cart/documents/requirements.md`, () => Response.json({ name: 'requirements.md', text: '要件の本文' }))
  handlers.set(`${BASE}/specs/shop-cart/owner`, () => Response.json({ owner: null }))
  await open('/projects/alpha/specs/shop-cart/requirements.md')

  expect(await screen.findByText('要件の本文')).toBeVisible()
  expect(crumbs().getByRole('link', { name: 'スペック' })).toHaveAttribute('href', '/projects/alpha/specs')
  expect(crumbs().getByText('shop-cart')).toBeInTheDocument()
})

it('サイドバーの 3 つの項目に別々のアイコンが付き、それぞれの画面が開く', async () => {
  handlers.set(`${BASE}/baseline`, () => Response.json({ features: [] }))
  handlers.set(`${BASE}/specs`, () => Response.json({ specs: [] }))
  handlers.set(`${BASE}/qa`, () => Response.json({ specs: [] }))
  const icons = manifest.contributes.sidebar.map((item) => registry.icons.get(`kiro/${item.id}`))
  expect(icons).not.toContain(undefined)
  expect(new Set(icons).size).toBe(3)
  for (const item of manifest.contributes.sidebar) {
    await open(`/projects/alpha/${manifest.contributes.pages.find((p) => p.id === item.page)!.path}`)
    expect(await screen.findByRole('heading', { level: 1, name: item.label })).toBeVisible()
    cleanup()
  }
})

it('ドキュメントの一覧が開き、パンくずが「プロジェクト / ドキュメント」になる', async () => {
  handlers.set(`${BASE}/baseline`, () => Response.json({ features: [{ name: 'agent-roles', title: '役割', updated_at: 1 }] }))
  await open('/projects/alpha/baseline')

  expect(await screen.findByRole('heading', { level: 1, name: 'ドキュメント' })).toBeVisible()
  expect(crumbs().getByRole('link', { name: 'アルファ' })).toHaveAttribute('href', '/projects/alpha')
  expect(crumbs().getByText('ドキュメント')).toBeInTheDocument()
})

it('機能の画面のパンくずは「プロジェクト / ドキュメント / 機能の名前」で、「ドキュメント」は一覧へのリンク', async () => {
  handlers.set(`${BASE}/baseline/agent-roles`, () => Response.json({
    name: 'agent-roles', title: '役割', updated_at: 1, documents: ['requirements.md', 'design.md'], changes: [],
  }))
  handlers.set(`${BASE}/baseline/agent-roles/documents/design.md`, () => Response.json({ name: 'design.md', text: '設計の本文' }))
  await open('/projects/alpha/baseline/agent-roles/design.md')

  expect(await screen.findByText('設計の本文')).toBeVisible()
  expect(crumbs().getByRole('link', { name: 'ドキュメント' })).toHaveAttribute('href', '/projects/alpha/baseline')
  expect(crumbs().getByText('agent-roles')).toBeInTheDocument()
})

it('ステアリングの画面のパンくずは「プロジェクト / steering / 名前」', async () => {
  handlers.set(`${BASE}/steering`, () => Response.json({ files: [{ name: 'tech.md', updated_at: 1 }] }))
  handlers.set(`${BASE}/steering/tech.md`, () => Response.json({ name: 'tech.md', text: '技術の本文' }))
  await open('/projects/alpha/steering/tech.md')

  expect(await screen.findByText('技術の本文')).toBeVisible()
  expect(crumbs().getByText('steering')).toBeInTheDocument()
  expect(crumbs().getByText('tech.md')).toBeInTheDocument()
})

it.each([
  ['スペック', '/projects/alpha/specs/nope', [`${BASE}/specs/nope`]],
  ['書類', '/projects/alpha/specs/shop-cart/missing.md', [`${BASE}/specs/shop-cart/documents/missing.md`]],
  ['ステアリング', '/projects/alpha/steering/missing.md', [`${BASE}/steering/missing.md`]],
])('無い%sを開くと「見つかりません」が出て、「無効です」は出ない', async (_what, path, missing) => {
  handlers.set(`${BASE}/specs/shop-cart`, () => Response.json(spec))
  handlers.set(`${BASE}/steering`, () => Response.json({ files: [] }))
  for (const url of missing) handlers.set(url, notFound)
  await open(path)

  expect(await screen.findByText('見つかりません')).toBeVisible()
  expect(screen.getByRole('link', { name: 'スペック一覧に戻る' })).toHaveAttribute('href', '/projects/alpha/specs')
  expect(screen.queryByText(/このプラグインは無効です/)).toBeNull()
  expect(screen.queryByText('本体のエラーの表示')).toBeNull()
})

it('無効なプロジェクトでは、スペックの一覧は「無効です」の知らせになり、サイドバーに「スペック」は出ない', async () => {
  handlers.set('/api/projects/alpha/plugins', () => Response.json({ plugins: [{ ...visible.plugins[0], enabled: false }], visible: [] }))
  await open('/projects/alpha/specs')

  expect(await screen.findByText(/このプラグインは無効です/)).toBeVisible()
  expect(screen.queryAllByRole('link', { name: 'スペック' })).toHaveLength(0)
})
