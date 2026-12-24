import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { LeanSettings } from './lean-settings'
import type { LeanSetting } from '../api'
import { bodyOf, fail, http, json, requestsTo, server } from '@/test/msw'

/** 保存の口 (PUT /api/plugins/kiro/projects/p/lean-setting) */
const saveUrl = '/api/plugins/kiro/projects/p/lean-setting'

const setting = (over: Partial<LeanSetting> = {}): LeanSetting => ({
  enabled: { value: true, source: 'default' },
  problems: [],
  ...over,
})

afterEach(cleanup)

const radio = (name: RegExp) => screen.getByRole<HTMLInputElement>('radio', { name })
const USE_NOTE = '計算や判定の決まりを追加するスペックで、決まりを Lean で書いて証明します。ツールが無いプロジェクトでは、最初に必要になったスペックがツールを入れます。'
const OFF_NOTE = 'どのスペックも Lean で証明しません。スペックを書く途中で、Lean を使うかを尋ねることもありません。'

describe('LeanSettings', () => {
  it('見出しと「使う」「使わない」の 2 つの選択肢と説明を出し、使うに既定の印を付ける', () => {
    render(<LeanSettings project="p" initial={setting()} />)
    expect(screen.getByRole('heading', { name: 'Lean による証明' })).toBeTruthy()
    expect(screen.getAllByRole('radio')).toHaveLength(2)
    expect(radio(/^使う/).checked).toBe(true)
    expect(radio(/^使わない/).checked).toBe(false)
    expect(radio(/^使う/).labels?.[0].textContent).toBe(`使う（既定）${USE_NOTE}`)
    expect(radio(/^使わない/).labels?.[0].textContent).toBe(`使わない${OFF_NOTE}`)
  })

  it('ファイルの値が使わないなら、使わないを選んだ状態で出す', () => {
    render(<LeanSettings project="p" initial={setting({ enabled: { value: false, source: 'file' } })} />)
    expect(radio(/^使わない/).checked).toBe(true)
    expect(radio(/^使う/).checked).toBe(false)
  })

  it('使わないを選んで保存すると false を送り、「保存しました」を出す', async () => {
    server.use(http.put(saveUrl, () => json(setting({ enabled: { value: false, source: 'file' } }))))
    render(<LeanSettings project="p" initial={setting()} />)
    fireEvent.click(radio(/^使わない/))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect(await screen.findByText('保存しました')).toBeTruthy()
    const sent = requestsTo(saveUrl, 'PUT')
    expect(sent).toHaveLength(1)
    expect(await bodyOf(sent[0])).toEqual({ enabled: false })
    expect(radio(/^使わない/).checked).toBe(true)
    // 次に値を変えたら消す
    fireEvent.click(radio(/^使う/))
    expect(screen.queryByText('保存しました')).toBeNull()
  })

  it('保存に失敗したら理由を出し、選んだ値を残す', async () => {
    server.use(http.put(saveUrl, () => fail(500, '保存できませんでした: 書けません')))
    render(<LeanSettings project="p" initial={setting()} />)
    fireEvent.click(radio(/^使わない/))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect((await screen.findByRole('alert')).textContent).toBe('保存できませんでした: 書けません')
    expect(radio(/^使わない/).checked).toBe(true)
    expect(screen.queryByText('保存しました')).toBeNull()
  })

  it('設定のファイルの問題を欄の上に出す', () => {
    const reason = 'enabled の値「maybe」は真偽ではないので、Lean を使う設定で動きます(書ける値: true・false)。'
    render(<LeanSettings project="p" initial={setting({ problems: [{ key: 'enabled', reason }] })} />)
    expect(screen.getByText(reason)).toBeTruthy()
  })
})
