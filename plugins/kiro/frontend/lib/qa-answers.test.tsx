import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { Answer, Edit, SaveState } from '../components/qa-question'
import type { QaQuestion, QaRecord } from '../api'
import { projectQaSource, type QaSource } from './qa'
import { olderRev, unsavedKind, useQaAnswers, type QaAnswersState } from './qa-answers'

const answer = (text: string, selected: string[] | null = null): Answer => ({ text, selected })
const edit = (draft: Answer, saved: Answer, save: SaveState): Edit => ({ draft, saved, rev: '1', save, savedAt: 0 })

describe('unsavedKind (保存できていない入力の種類)', () => {
  it('回答欄に触れていない質問 (edit が無い) は null', () => {
    expect(unsavedKind(undefined)).toBeNull()
  })

  it('保存済み (書きかけと保存済みが同じ) なら null', () => {
    expect(unsavedKind(edit(answer('a'), answer('a'), 'idle'))).toBeNull()
    expect(unsavedKind(edit(answer('a'), answer('a'), 'saved'))).toBeNull()
    // 選択の並びの順は問わない
    expect(unsavedKind(edit(answer('', ['B', 'A']), answer('', ['A', 'B']), 'saved'))).toBeNull()
  })

  it('書きかけ (保存済みと違う) と保存中は waiting', () => {
    expect(unsavedKind(edit(answer('ab'), answer('a'), 'idle'))).toBe('waiting')
    expect(unsavedKind(edit(answer('ab'), answer('a'), 'saved'))).toBe('waiting')
    expect(unsavedKind(edit(answer('', ['A']), answer('', []), 'idle'))).toBe('waiting')
    expect(unsavedKind(edit(answer('a'), answer('a'), 'saving'))).toBe('waiting')
    expect(unsavedKind(edit(answer('ab'), answer('a'), 'saving'))).toBe('waiting')
  })

  it('保存に失敗したら failed (書きかけが保存済みと同じでも)', () => {
    expect(unsavedKind(edit(answer('ab'), answer('a'), 'failed'))).toBe('failed')
    expect(unsavedKind(edit(answer('a'), answer('a'), 'failed'))).toBe('failed')
  })

  it('食い違いなら conflict (書きかけが保存済みと同じでも)', () => {
    expect(unsavedKind(edit(answer('ab'), answer('a'), 'conflict'))).toBe('conflict')
    expect(unsavedKind(edit(answer('a'), answer('a'), 'conflict'))).toBe('conflict')
  })
})

describe('olderRev (版の前後)', () => {
  it('番号として比べ、桁の数が違っても数の大小で決める', () => {
    expect(olderRev('2', '3')).toBe(true)
    expect(olderRev('9', '10')).toBe(true)
    expect(olderRev('3', '3')).toBe(false)
    expect(olderRev('10', '9')).toBe(false)
  })

  it('番号として読めない版は、古いとみなさない', () => {
    expect(olderRev('rev-file', '3')).toBe(false)
    expect(olderRev('2', 'rev-new')).toBe(false)
    expect(olderRev('', '1')).toBe(false)
  })
})

describe('useQaAnswers の「ファイルの内容にする」(onAdopt)', () => {
  const question = (status: QaQuestion['status'], answer: string, rev: string): QaQuestion => ({
    kind: 'question', id: 'Q-01', title: '保存先', status, select: null, background: '', question: '保存先は', why: '',
    choices: [], recommendation: '', answer, conclusion: '', history: [], rev,
  })
  const record = (item: QaQuestion): QaRecord => ({ path: '.kiro/specs/demo/qa', interview: null, interview_problems: [], questions: [item] })

  async function loadedWith(item: QaQuestion) {
    const source: QaSource = { ...projectQaSource('proj', 'demo'), read: async () => record(item) }
    const hook = renderHook(() => useQaAnswers({ source, working: false, onSend: async () => true }))
    await waitFor(() => expect(hook.result.current.loaded.kind).toBe('loaded'))
    return hook
  }
  const shown = (state: QaAnswersState) => state.loaded.kind === 'loaded' ? state.loaded.document.questions[0] : undefined

  it('渡された質問が画面の質問より古い版なら、画面の質問のまま (状況を戻さない) にし、回答欄もそちらにそろえる', async () => {
    const { result } = await loadedWith(question('確定', 'S3 にする', '5'))
    act(() => result.current.onAdopt('Q-01', question('回答済', 'S3', '2')))
    expect(shown(result.current)).toMatchObject({ status: '確定', answer: 'S3 にする', rev: '5' })
    expect(result.current.edits['Q-01']).toMatchObject({ draft: { text: 'S3 にする' }, rev: '5', save: 'idle' })
    expect(result.current.counts.confirmed).toBe(1)
  })

  it('渡された質問が新しい版なら、それで置き換える', async () => {
    const { result } = await loadedWith(question('回答済', 'S3', '2'))
    act(() => result.current.onAdopt('Q-01', question('確定', 'S3 にする', '3')))
    expect(shown(result.current)).toMatchObject({ status: '確定', answer: 'S3 にする', rev: '3' })
    expect(result.current.edits['Q-01']).toMatchObject({ draft: { text: 'S3 にする' }, rev: '3' })
  })
})
