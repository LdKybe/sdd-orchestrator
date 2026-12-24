import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Outlet, RouterProvider, useParams } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { noConversationHost, SpecScreensHostContext } from '../lib/host'
import { webChatHost } from '../host/web-chat'
import { SpecBackButton } from './spec-back-button'
import type { SpecOwner } from '../api'
import { fetchRoutes, type RouteInit, server } from '@/test/msw'

const handlers = new Map<string, () => Response | Promise<Response>>()
const fetchMock = vi.fn(async (url: string, init?: RouteInit) => {
  const handler = handlers.get(`${init?.method ?? 'GET'} ${url}`)
  if (!handler) throw Error(`想定外のリクエスト ${init?.method ?? 'GET'} ${url}`)
  return handler()
})
const json = (key: string, data: unknown) => handlers.set(key, () => Response.json(data))
const owner = (agent: string, name: string, ended = false): { owner: SpecOwner } =>
  ({ owner: { agent, name, ended, orchestrating: false } })

const X = '/api/plugins/kiro/projects/alpha/specs/x/owner'
const Y = '/api/plugins/kiro/projects/alpha/specs/y/owner'
/** 既定: スペック x の担当は会話 s-1 */
function serveDefault() {
  json(`GET ${X}`, owner('s-1', '要件を書いた会話'))
}

function ChatPage() {
  const { sessionId } = useParams()
  return <p>会話の画面 {sessionId}</p>
}

// 上の帯 (RootLayout) と同じく、ボタンは全画面に共通の枠に置き、URL の引数は子のルートから読む
let router: ReturnType<typeof createMemoryRouter>
async function open(path: string, host = webChatHost) {
  await act(async () => {
    router = createMemoryRouter([{
      path: '/',
      element: <><header><SpecScreensHostContext value={host}><SpecBackButton /></SpecScreensHostContext></header><Outlet /></>,
      children: [
        { index: true, element: <p>ダッシュボード</p> },
        { path: 'chat/:sessionId', element: <ChatPage /> },
        { path: 'projects/:project/specs', element: <p>スペック一覧</p> },
        { path: 'projects/:project/steering/:name', element: <p>steering の画面</p> },
        { path: 'projects/:project/specs/:spec', element: <p>スペックの書類の画面</p> },
        { path: 'projects/:project/specs/:spec/:doc', element: <p>スペックの書類の画面</p> },
      ],
    }], { initialEntries: [path] })
    render(<RouterProvider router={router} />)
  })
}

const sessionCalls = () => fetchMock.mock.calls.map(([url]) => url).filter((u) => /\/owner(\?|$)/.test(u))
const backLink = () => screen.getByRole('link', { name: /^会話に戻る: / })

beforeEach(() => { server.use(fetchRoutes(fetchMock)) })
afterEach(() => {
  cleanup()
  router?.dispose()
  handlers.clear()
  fetchMock.mockClear()
})

it.each(['/projects/alpha/specs/x', '/projects/alpha/specs/x/design.md'])(
  'スペックの書類の画面 (%s) では、ボタンを 1 つ出す',
  async (path) => {
    serveDefault()
    await open(path)
    await act(async () => {})

    expect(screen.getAllByRole('link', { name: /^会話に戻る: / })).toHaveLength(1)
    expect(sessionCalls()).toEqual([X])
  },
)

it.each(['/', '/projects/alpha/specs', '/projects/alpha/steering/product.md', '/chat/s-1'])(
  'スペックの書類の画面以外 (%s) では、ボタンを出さず、会話も取りに行かない',
  async (path) => {
    serveDefault()
    await open(path)
    await act(async () => {})

    expect(screen.queryByRole('link', { name: /会話に戻る/ })).toBeNull()
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    expect(fetchMock).not.toHaveBeenCalled()
  },
)

it('担当の会話を移り先にし、その名前を出す。支援技術向けの名前と全名の title を持ち、押すと会話の画面に移る', async () => {
  serveDefault()
  await open('/projects/alpha/specs/x')
  await act(async () => {})

  const link = backLink()
  expect(link).toHaveAccessibleName('会話に戻る: 要件を書いた会話')
  expect(link).toHaveAttribute('href', '/chat/s-1')
  expect(link).toHaveAttribute('title', '要件を書いた会話')
  expect(link).toHaveTextContent('要件を書いた会話')
  // 名前は 1 行に省略し、狭い画面では道しるべより先に広がりすぎない
  expect(screen.getByText('要件を書いた会話')).toHaveClass('truncate')
  expect(link).toHaveClass('max-w-[45%]', 'md:max-w-xs', 'min-w-0', 'shrink')

  await userEvent.setup().click(link)
  expect(screen.getByText('会話の画面 s-1')).toBeVisible()
  expect(router.state.location.pathname).toBe('/chat/s-1')
})

it('応答が届くまでは「会話を調べています…」を押せないボタンで出し、押しても移らない', async () => {
  let release!: () => void
  handlers.set(`GET ${X}`, () => new Promise<Response>((resolve) => {
    release = () => resolve(Response.json(owner('s-1', '要件を書いた会話')))
  }))
  await open('/projects/alpha/specs/x')

  const button = screen.getByRole('button', { name: '会話を調べています…' })
  expect(button).toBeDisabled()
  expect(button).toHaveTextContent('会話を調べています…')
  expect(screen.queryByRole('link')).toBeNull()
  await userEvent.setup().click(button)
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/x')

  await act(async () => release())
  expect(screen.queryByRole('button')).toBeNull()
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')
})

it('担当が無ければ「担当の会話なし」を押せないボタンで出し、押しても移らない', async () => {
  json(`GET ${X}`, { owner: null })
  await open('/projects/alpha/specs/x/requirements.md')
  await act(async () => {})

  const button = screen.getByRole('button', { name: '会話に戻る: このスペックの担当の会話はありません' })
  expect(button).toBeDisabled()
  expect(button).toHaveTextContent('担当の会話なし')
  expect(screen.queryByRole('link')).toBeNull()
  await userEvent.setup().click(button)
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/x/requirements.md')
})

it.each([
  ['サーバーが失敗を返した', () => new Response('{"detail":"Not Found"}', { status: 404 })],
  ['通信が切れた', () => { throw new TypeError('Failed to fetch') }],
])('%s とき、「会話を取得できません」を押せないボタンで出し、押しても移らない', async (_, handler) => {
  handlers.set(`GET ${X}`, handler)
  await open('/projects/alpha/specs/x')
  await act(async () => {})

  const button = screen.getByRole('button', { name: '会話に戻る: 担当の会話を取得できませんでした' })
  expect(button).toBeDisabled()
  expect(button).toHaveTextContent('会話を取得できません')
  expect(screen.queryByRole('link')).toBeNull()
  await userEvent.setup().click(button)
  expect(router.state.location.pathname).toBe('/projects/alpha/specs/x')
})

it('同じスペックの中で書類を切り替えても、取り直さず同じ移り先を出し続ける', async () => {
  serveDefault()
  await open('/projects/alpha/specs/x')
  await act(async () => {})
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')

  await act(async () => { await router.navigate('/projects/alpha/specs/x/design.md') })
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')
  await act(async () => { await router.navigate('/projects/alpha/specs/x/tasks.md') })
  await act(async () => {})
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')
  expect(sessionCalls()).toEqual([X])
})

it('別のスペックに移ると取り直し、前のスペックの遅れた応答は捨てる', async () => {
  let releaseOld!: () => void
  let oldSignal: AbortSignal | null | undefined
  fetchMock.mockImplementationOnce(async (url: string, init?: RouteInit) => {
    expect(url).toBe(X)
    oldSignal = init?.signal
    return new Promise<Response>((resolve) => {
      releaseOld = () => resolve(Response.json(owner('s-old', '前のスペックの会話')))
    })
  })
  let releaseNew!: () => void
  handlers.set(`GET ${Y}`, () => new Promise<Response>((resolve) => {
    releaseNew = () => resolve(Response.json(owner('s-new', '別のスペックの会話')))
  }))
  await open('/projects/alpha/specs/x')

  await act(async () => { await router.navigate('/projects/alpha/specs/y/requirements.md') })
  // 前の要求は止め、新しいスペックの応答が届くまでは調べていることを示す
  expect(oldSignal?.aborted).toBe(true)
  expect(screen.getByRole('button', { name: '会話を調べています…' })).toBeDisabled()
  await act(async () => releaseOld())
  expect(screen.queryByText('前のスペックの会話')).toBeNull()
  expect(screen.getByRole('button', { name: '会話を調べています…' })).toBeDisabled()

  await act(async () => releaseNew())
  expect(backLink()).toHaveAccessibleName('会話に戻る: 別のスペックの会話')
  expect(backLink()).toHaveAttribute('href', '/chat/s-new')
  expect(screen.queryByText('前のスペックの会話')).toBeNull()
  expect(sessionCalls()).toEqual([X, Y])
})

it('前のスペックの移り先を出したあとで別のスペックに移ると、すぐに前の移り先を消し、新しい応答が届くまで調べていることを示す', async () => {
  serveDefault()
  let releaseNew!: () => void
  handlers.set(`GET ${Y}`, () => new Promise<Response>((resolve) => {
    releaseNew = () => resolve(Response.json(owner('s-new', '別のスペックの会話')))
  }))
  await open('/projects/alpha/specs/x')
  await act(async () => {})
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')

  await act(async () => { await router.navigate('/projects/alpha/specs/y') })
  // y の応答を待っている間も、x の移り先は残さない
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.queryByText('要件を書いた会話')).toBeNull()
  expect(screen.getByRole('button', { name: '会話を調べています…' })).toBeDisabled()

  await act(async () => releaseNew())
  expect(screen.queryByRole('button')).toBeNull()
  expect(backLink()).toHaveAccessibleName('会話に戻る: 別のスペックの会話')
  expect(backLink()).toHaveAttribute('href', '/chat/s-new')
  expect(sessionCalls()).toEqual([X, Y])
})

it('前のスペックで取得に失敗していても、別のスペックでは決め直す', async () => {
  handlers.set(`GET ${X}`, () => new Response('', { status: 500 }))
  json(`GET ${Y}`, owner('s-new', '別のスペックの会話'))
  await open('/projects/alpha/specs/x')
  await act(async () => {})
  expect(screen.getByRole('button', { name: '会話に戻る: 担当の会話を取得できませんでした' })).toBeDisabled()

  await act(async () => { await router.navigate('/projects/alpha/specs/y') })
  await act(async () => {})
  expect(screen.queryByRole('button')).toBeNull()
  expect(backLink()).toHaveAttribute('href', '/chat/s-new')
})

it('エージェントのワークツリーの写しの画面 (?agent=) では、そのエージェントを指定して担当を取りに行き、移り先にする', async () => {
  // 本体に無いスペックは、指定が無いと 404 になる (ワークツリーにだけある)
  handlers.set(`GET ${X}`, () => new Response('{"detail":"Not found"}', { status: 404 }))
  json(`GET ${X}?agent=a-1`, owner('a-1', '設計者'))
  await open('/projects/alpha/specs/x/requirements.md?agent=a-1')
  await act(async () => {})

  expect(backLink()).toHaveAccessibleName('会話に戻る: 設計者')
  expect(backLink()).toHaveAttribute('href', '/chat/a-1')
  expect(sessionCalls()).toEqual([`${X}?agent=a-1`])
})

it('同じスペックでも、指定するエージェントが変われば取り直す', async () => {
  serveDefault()
  json(`GET ${X}?agent=a-1`, owner('a-1', '設計者'))
  await open('/projects/alpha/specs/x?agent=a-1')
  await act(async () => {})
  expect(backLink()).toHaveAttribute('href', '/chat/a-1')

  await act(async () => { await router.navigate('/projects/alpha/specs/x') })
  await act(async () => {})
  expect(backLink()).toHaveAttribute('href', '/chat/s-1')
  expect(sessionCalls()).toEqual([`${X}?agent=a-1`, X])
})

it('担当が終了していても、担当の会話に移れる (終了した会話は読める)', async () => {
  json(`GET ${X}`, owner('s-9', '終わった設計者', true))
  await open('/projects/alpha/specs/x')
  await act(async () => {})

  expect(backLink()).toHaveAccessibleName('会話に戻る: 終わった設計者')
  expect(backLink()).toHaveAttribute('href', '/chat/s-9')
})

it('会話の仕組みが無い環境では、ボタンを出さない', async () => {
  await open('/projects/alpha/specs/x', noConversationHost)
  expect(screen.getByText('スペックの書類の画面')).toBeVisible()
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
})
