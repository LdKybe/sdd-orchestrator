import '@testing-library/jest-dom/vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createRef, useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { OtherRow, type OtherRowHandle } from './qa-other-row'
import { installMedia } from '@/test/browser'

afterEach(() => {
  cleanup()
})

/** 幅の判定 (matchMedia) を差し替える。「その他」の行は幅で形を変えないことを、両方の幅で確かめる */
function stubWidth(wide: boolean) {
  installMedia(() => wide)
}

type Options = { text?: string; select?: 'single' | 'multi'; disabled?: boolean }

/** 自由入力を持つ小さな使う側。onDraft で受けた文章を text に戻す */
function show({ text = '', select = 'multi', disabled = false }: Options = {}) {
  const calls = {
    onDraft: vi.fn<(id: string, text: string) => void>(),
    onBlur: vi.fn<() => void>(),
    onPicked: vi.fn<() => void>(),
  }
  const ref = createRef<OtherRowHandle>()
  // 最後に描いた文章。onPicked が描き直しの前 (onDraft と同じ出来事の中) に呼ばれたかを見るために使う
  const seen = { rendered: text, atPicked: [] as string[] }
  calls.onPicked.mockImplementation(() => { seen.atPicked.push(seen.rendered) })
  function Harness() {
    const [value, setValue] = useState(text)
    seen.rendered = value
    return <>
      <OtherRow ref={ref} id="Q-01" text={value} select={select} disabled={disabled}
        onDraft={(id, next) => { calls.onDraft(id, next); setValue(next) }}
        onBlur={calls.onBlur} onPicked={calls.onPicked} />
      <output data-testid="text">{value}</output>
    </>
  }
  render(<Harness />)
  return { ...calls, ref, seen, text: () => screen.getByTestId('text').textContent }
}

const field = () => screen.getByRole('textbox', { name: 'Q-01 の回答' })
const mark = () => screen.getByRole('checkbox', { name: 'その他' })
const row = () => screen.getByTestId('qa-other-row')

describe.each([['広い幅', true], ['スマホ相当の幅', false]])('OtherRow %s', (_name, wide) => {
  it('はじめから、印と「その他」の文字と、薄い字の案内のある入力欄が見える', () => {
    stubWidth(wide)
    show()
    expect(mark()).not.toBeChecked()
    expect(screen.getByText('その他')).toBeVisible()
    expect(field()).toBeVisible()
    expect(field()).toHaveAttribute('placeholder', '選択肢に無い回答を入力')
    expect(row()).toHaveAttribute('data-state', 'off')
    // 印、文字、入力欄の順に並ぶ
    expect(mark().compareDocumentPosition(screen.getByText('その他')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByText('その他').compareDocumentPosition(field()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('書き始めると選んだ状態になり、onDraft と同じ出来事で onPicked を 1 回呼ぶ。すべて消すと外れる', async () => {
    stubWidth(wide)
    const user = userEvent.setup()
    const calls = show()
    await user.type(field(), 'ab')
    expect(calls.onPicked).toHaveBeenCalledTimes(1)
    expect(calls.seen.atPicked).toEqual([''])
    expect(mark()).toBeChecked()
    expect(row()).toHaveAttribute('data-state', 'on')
    await user.clear(field())
    expect(calls.text()).toBe('')
    expect(mark()).not.toBeChecked()
    expect(row()).toHaveAttribute('data-state', 'off')
  })

  it('空白だけを書いても選んだ状態にせず、見える文字を書いたときに onPicked を呼ぶ', async () => {
    stubWidth(wide)
    const user = userEvent.setup()
    const calls = show()
    await user.type(field(), ' ')
    expect(calls.onPicked).not.toHaveBeenCalled()
    expect(mark()).not.toBeChecked()
    await user.type(field(), 'x')
    expect(calls.onPicked).toHaveBeenCalledTimes(1)
  })

  it('印を押すと入力欄にフォーカスし、選んだ状態も文章も変えない', async () => {
    stubWidth(wide)
    const user = userEvent.setup()
    const calls = show({ text: 'メモ' })
    await user.click(mark())
    expect(field()).toHaveFocus()
    expect(mark()).toBeChecked()
    expect(calls.onDraft).not.toHaveBeenCalled()
    cleanup()
    show({ select: 'single' })
    await userEvent.setup().click(mark())
    expect(field()).toHaveFocus()
    expect(mark()).not.toBeChecked()
  })

  it('「その他」の文字を押しても入力欄にフォーカスする', async () => {
    stubWidth(wide)
    const user = userEvent.setup()
    show()
    await user.click(screen.getByText('その他'))
    expect(field()).toHaveFocus()
  })

  it('保存済みの自由入力があれば選んだ状態で文章を出す', () => {
    stubWidth(wide)
    show({ text: '保存済み' })
    expect(mark()).toBeChecked()
    expect(field()).toHaveValue('保存済み')
  })

  it('印の形は選び方で変わる (1 つだけは丸、複数可は四角)', () => {
    stubWidth(wide)
    show({ select: 'single' })
    expect(mark()).toHaveAttribute('data-mark', 'round')
    cleanup()
    show({ select: 'multi' })
    expect(mark()).toHaveAttribute('data-mark', 'square')
  })

  it('clear() で文章を空にして外れる。選んでいないときは何もしない', () => {
    stubWidth(wide)
    const calls = show({ text: 'メモ' })
    act(() => calls.ref.current?.clear())
    expect(calls.onDraft).toHaveBeenLastCalledWith('Q-01', '')
    expect(mark()).not.toBeChecked()
    cleanup()
    const empty = show()
    act(() => empty.ref.current?.clear())
    expect(empty.onDraft).not.toHaveBeenCalled()
  })

  it('欄を離れると onBlur を呼ぶ', async () => {
    stubWidth(wide)
    const user = userEvent.setup()
    const calls = show()
    await user.click(field())
    await user.tab()
    expect(calls.onBlur).toHaveBeenCalled()
  })

  it('止めている間は印も入力欄も押せない', () => {
    stubWidth(wide)
    show({ disabled: true })
    expect(mark()).toBeDisabled()
    expect(field()).toBeDisabled()
  })
})

it('matchMedia が無い環境でも同じ形で出す', () => {
  show()
  expect(screen.getByText('その他')).toBeVisible()
  expect(field()).toBeVisible()
})
