import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { ImplFlowSettings } from './impl-flow-settings'
import type { ImplFlow } from '../api'
import { bodyOf, fail, http, json, requestsTo, server } from '@/test/msw'

/** 保存の口 (PUT /api/plugins/kiro/projects/p/impl-flow) */
const saveUrl = '/api/plugins/kiro/projects/p/impl-flow'

const flow = (over: Partial<ImplFlow> = {}): ImplFlow => ({
  implementer: { value: 'main', source: 'default' },
  review: { value: 'major', source: 'default' },
  problems: [],
  ...over,
})

afterEach(cleanup)

const radio = (name: RegExp) => screen.getByRole<HTMLInputElement>('radio', { name })

describe('ImplFlowSettings', () => {
  it('いまの値を選んだ状態にし、既定の選択肢に印を付ける', () => {
    render(<ImplFlowSettings project="p" initial={flow({ review: { value: 'task', source: 'file' } })} />)
    expect(screen.getByRole('heading', { name: '実装の進め方' })).toBeTruthy()
    expect(radio(/小さなタスク/).checked).toBe(true)
    expect(radio(/大きなタスク/).checked).toBe(false)
    expect(radio(/大きなタスク/).labels?.[0].textContent).toMatch(/（既定）/)
    expect(radio(/途中ではレビューしない/).labels?.[0].textContent).not.toMatch(/既定/)
    expect(screen.getAllByRole('radio')).toHaveLength(5)
  })

  it('だれが実装するかの今の値を選んだ状態にし、既定の選択肢に印を付ける', () => {
    render(<ImplFlowSettings project="p" initial={flow({ implementer: { value: 'subagent', source: 'file' } })} />)
    expect(screen.getAllByRole('group').map((g) => g.querySelector('legend')?.textContent)).toEqual(['だれが実装するか', 'いつレビューするか'])
    expect(radio(/別のエージェントに任せる/).checked).toBe(true)
    expect(radio(/会話のエージェントが自分で実装する/).checked).toBe(false)
    expect(radio(/会話のエージェントが自分で実装する/).labels?.[0].textContent).toMatch(/（既定）/)
    expect(radio(/別のエージェントに任せる/).labels?.[0].textContent).not.toMatch(/既定/)
  })

  it('大きなタスクごと・小さなタスクごとの説明に、小さな変更の点検の 1 文がある', () => {
    render(<ImplFlowSettings project="p" initial={flow()} />)
    const sentence = '小さな変更では、実装のあとに変更の全体を 1 回レビューします。'
    expect(radio(/大きなタスク/).labels?.[0].textContent).toContain(sentence)
    expect(radio(/小さなタスク/).labels?.[0].textContent).toContain(`誤りに早く気づけますが、レビューの回数が増えます。${sentence}`)
    expect(radio(/途中ではレビューしない/).labels?.[0].textContent).not.toContain(sentence)
  })

  it('選んで保存すると選んだ値を送り、「保存しました」を出す', async () => {
    server.use(http.put(saveUrl, () => json(flow({ implementer: { value: 'subagent', source: 'file' }, review: { value: 'none', source: 'file' } }))))
    render(<ImplFlowSettings project="p" initial={flow()} />)
    fireEvent.click(screen.getByRole('radio', { name: /別のエージェントに任せる/ }))
    fireEvent.click(screen.getByRole('radio', { name: /途中ではレビューしない/ }))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect(await screen.findByText('保存しました')).toBeTruthy()
    const sent = requestsTo(saveUrl, 'PUT')
    expect(sent).toHaveLength(1)
    expect(await bodyOf(sent[0])).toEqual({ implementer: 'subagent', review: 'none' })
    expect(radio(/別のエージェントに任せる/).checked).toBe(true)
    // 次に値を変えたら消す
    fireEvent.click(screen.getByRole('radio', { name: /小さなタスク/ }))
    expect(screen.queryByText('保存しました')).toBeNull()
  })

  it('保存に失敗したら理由を出し、選んだ値を残す', async () => {
    server.use(http.put(saveUrl, () => fail(500, '保存できませんでした: 書けません')))
    render(<ImplFlowSettings project="p" initial={flow()} />)
    fireEvent.click(screen.getByRole('radio', { name: /小さなタスク/ }))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect((await screen.findByRole('alert')).textContent).toBe('保存できませんでした: 書けません')
    expect(radio(/小さなタスク/).checked).toBe(true)
    expect(screen.queryByText('保存しました')).toBeNull()
  })

  it('設定のファイルの問題を欄の上に出す', () => {
    const problems: ImplFlow['problems'] = [{ key: 'review', reason: 'review の値「sometimes」は使えないので、既定の major で動きます。' }]
    render(<ImplFlowSettings project="p" initial={flow({ problems })} />)
    expect(screen.getByText(/sometimes/)).toBeTruthy()
  })
})
