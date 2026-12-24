import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, expect, it } from 'vitest'

import { webChatHost } from '../host/web-chat'
import { noConversationHost, SpecScreensHostContext } from '../lib/host'
import { WorktreeNote } from './worktree-note'
import { server } from '@/test/msw'

afterEach(cleanup)

const show = async (agent: string | undefined, host = webChatHost) => {
  await act(async () => {
    render(
      <SpecScreensHostContext value={host}>
        <div data-testid="note"><WorktreeNote agent={agent} /></div>
      </SpecScreensHostContext>,
    )
  })
  await act(async () => {})
}
const note = () => screen.getByTestId('note')
const chat = (worktree: { path: string; branch: string; exists: boolean } | null) =>
  server.use(http.get('/api/sessions/a1/info', () => HttpResponse.json({ project: 'alpha', worktree, ended: false, archived_at: null, blocked: null })))

it('ブランチの名前があれば「ブランチ … のコピーです」', async () => {
  chat({ path: '/w/a1', branch: 'agent/a1', exists: true })
  await show('a1')
  expect(await screen.findByText('agent/a1')).toBeVisible()
  expect(note()).toHaveTextContent('ブランチ agent/a1 のコピーです')
})

it.each([
  ['取れない', () => chat(null)],
  ['読み込みに失敗する', () => server.use(http.get('/api/sessions/a1/info', () => HttpResponse.json({ detail: 'down' }, { status: 500 })))],
])('ブランチの名前が%sときは「エージェントのワークツリーのコピーです」', async (_, answer) => {
  answer()
  await show('a1')
  expect(note()).toHaveTextContent('エージェントのワークツリーのコピーです')
  expect(screen.queryByText(/ブランチ/)).toBeNull()
})

it('会話の仕組みが無い環境でも「エージェントのワークツリーのコピーです」', async () => {
  await show('a1', noConversationHost)
  expect(note()).toHaveTextContent('エージェントのワークツリーのコピーです')
})

it('エージェントが無ければ何も出さない', async () => {
  await show(undefined)
  expect(note()).toBeEmptyDOMElement()
})
