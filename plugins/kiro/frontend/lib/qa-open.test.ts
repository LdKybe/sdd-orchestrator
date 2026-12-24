import { describe, expect, it } from 'vitest'

import type { QaBroken, QaQuestion, QaStatus } from '../api'
import { isSettled, opened, reconcile, toggled, type OpenState } from './qa-open'

const question = (id: string, status: QaStatus): QaQuestion => ({
  kind: 'question', id, title: `件名 ${id}`, status, select: null, background: '', question: '', why: '',
  choices: [], recommendation: '', answer: '', conclusion: '', history: [], rev: '1',
})
const broken = (id: string): QaBroken => ({ kind: 'broken', id, file: `${id}.yaml`, problems: [], text: '' })
const none: ReadonlySet<string> = new Set()

describe('isSettled (決着した質問か)', () => {
  it('確定・取り下げは決着、未回答・回答済・回答済(変更)は答えが要る', () => {
    expect(isSettled('確定')).toBe(true)
    expect(isSettled('取り下げ')).toBe(true)
    expect(isSettled('未回答')).toBe(false)
    expect(isSettled('回答済')).toBe(false)
    expect(isSettled('回答済(変更)')).toBe(false)
  })
})

describe('reconcile (質問の並びを開閉の状態に取り込む)', () => {
  it('初めて見た質問: 決着していれば閉じ、答えが要れば開く。「インタビューについて」は閉じている (3.1, 3.2)', () => {
    const state = reconcile(null, 'i1', [
      question('Q1', '未回答'), question('Q2', '回答済'), question('Q3', '回答済(変更)'),
      question('Q4', '確定'), question('Q5', '取り下げ'),
    ], none)
    expect(state).toEqual({
      interview: 'i1',
      open: { Q1: true, Q2: true, Q3: true, Q4: false, Q5: false },
      settled: { Q1: false, Q2: false, Q3: false, Q4: true, Q5: true },
      aboutOpen: false,
    })
  })

  it('答えが要る質問が決着したら閉じる。手で開けていても閉じる (4.1)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '回答済'), question('Q2', '確定')], none)
    state = opened(state, 'Q2')
    state = reconcile(state, 'i1', [question('Q1', '確定'), question('Q2', '確定')], none)
    expect(state.open).toEqual({ Q1: false, Q2: true })
    // 手で開けた質問が決着で閉じる: 聞き直し → 手で開けたまま → 再び確定
    state = reconcile(state, 'i1', [question('Q1', '未回答'), question('Q2', '確定')], none)
    expect(state.open.Q1).toBe(true)
    state = reconcile(state, 'i1', [question('Q1', '確定'), question('Q2', '確定')], none)
    expect(state.open.Q1).toBe(false)
  })

  it('決着した質問が答えが要る質問に変わったら、手で閉じていても開く (4.2)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '回答済')], none)
    state = toggled(state, 'Q1')
    expect(state.open.Q1).toBe(false)
    state = reconcile(state, 'i1', [question('Q1', '確定')], none)
    expect(state.open.Q1).toBe(false)
    state = reconcile(state, 'i1', [question('Q1', '未回答')], none)
    expect(state.open.Q1).toBe(true)
  })

  it('取り下げから回答済(変更)に変わっても開く (4.2)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '取り下げ')], none)
    state = reconcile(state, 'i1', [question('Q1', '回答済(変更)')], none)
    expect(state.open.Q1).toBe(true)
  })

  it('同じ側の中の変化では開閉を変えない (4.3)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '未回答'), question('Q2', '確定'), question('Q3', '未回答')], none)
    state = toggled(state, 'Q3') // 手で閉じた答えが要る質問
    state = opened(state, 'Q2') // 手で開けた決着した質問
    const before = state
    state = reconcile(state, 'i1', [question('Q1', '回答済'), question('Q2', '取り下げ'), question('Q3', '回答済(変更)')], none)
    expect(state.open).toEqual(before.open)
    expect(state.open).toEqual({ Q1: true, Q2: true, Q3: false })
  })

  it('決着しても、保存できていない入力があれば開閉を変えない (4.4)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '回答済'), question('Q2', '回答済')], none)
    state = toggled(state, 'Q2') // 手で閉じていた
    state = reconcile(state, 'i1', [question('Q1', '確定'), question('Q2', '確定')], new Set(['Q1', 'Q2']))
    expect(state.open).toEqual({ Q1: true, Q2: false })
    expect(state.settled).toEqual({ Q1: true, Q2: true })
  })

  it('保存できていない入力で開いたまま残った質問は、次の取り込みで入力が無くなっても閉じない (4.5)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '回答済')], none)
    state = reconcile(state, 'i1', [question('Q1', '確定')], new Set(['Q1']))
    expect(state.open.Q1).toBe(true)
    const kept = state
    state = reconcile(state, 'i1', [question('Q1', '確定')], none)
    expect(state.open.Q1).toBe(true)
    expect(state).toBe(kept)
  })

  it('答えが要る質問に保存できていない入力があっても、そのまま開いている (unsaved は決着した側へ変わった回だけ見る)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '確定')], none)
    state = reconcile(state, 'i1', [question('Q1', '未回答')], new Set(['Q1']))
    expect(state.open.Q1).toBe(true)
  })

  it('それまで無かった質問が加わったら、状況に応じて開閉する。今ある質問は変えない (4.6)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '未回答')], none)
    state = toggled(state, 'Q1')
    state = reconcile(state, 'i1', [question('Q1', '未回答'), question('Q2', '未回答'), question('Q3', '確定')], none)
    expect(state.open).toEqual({ Q1: false, Q2: true, Q3: false })
  })

  it('面談の鍵が変わったら、すべてを初めて見た質問として扱い、「インタビューについて」を閉じる (3.9, 7.4)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '未回答'), question('Q2', '確定')], none)
    state = toggled(state, 'Q1')
    state = opened(state, 'Q2')
    state = { ...state, aboutOpen: true }
    const next = reconcile(state, 'i2', [question('Q1', '未回答'), question('Q2', '確定')], none)
    expect(next).toEqual({
      interview: 'i2',
      open: { Q1: true, Q2: false },
      settled: { Q1: false, Q2: true },
      aboutOpen: false,
    })
  })

  it('面談の鍵が変わった回は、決着した質問に保存できていない入力があっても初めて見た質問として閉じる', () => {
    const state = reconcile(null, 'i1', [question('Q1', '未回答')], none)
    const next = reconcile(state, 'i2', [question('Q1', '確定')], new Set(['Q1']))
    expect(next.open.Q1).toBe(false)
  })

  it('読めない質問と、並びから無くなった質問は、状態に入れない (8.2)', () => {
    let state = reconcile(null, 'i1', [question('Q1', '未回答'), broken('Q2'), question('Q3', '確定')], none)
    expect(state.open).toEqual({ Q1: true, Q3: false })
    expect(state.settled).toEqual({ Q1: false, Q3: true })
    state = reconcile(state, 'i1', [question('Q1', '未回答')], none)
    expect(state.open).toEqual({ Q1: true })
    expect(state.settled).toEqual({ Q1: false })
  })

  it('無くなって戻った質問は、初めて見た質問として扱う', () => {
    let state = reconcile(null, 'i1', [question('Q1', '未回答')], none)
    state = toggled(state, 'Q1')
    state = reconcile(state, 'i1', [], none)
    state = reconcile(state, 'i1', [question('Q1', '未回答')], none)
    expect(state.open.Q1).toBe(true)
  })

  it('読めた質問が読めなくなったら状態から落とし、読めるようになったら初めて見た質問として扱う', () => {
    let state = reconcile(null, 'i1', [question('Q1', '確定')], none)
    state = opened(state, 'Q1')
    state = reconcile(state, 'i1', [broken('Q1')], none)
    expect(state.open).toEqual({})
    state = reconcile(state, 'i1', [question('Q1', '確定')], none)
    expect(state.open.Q1).toBe(false)
  })

  it('変わる所が無ければ、渡された状態をそのまま返す (同じ参照)', () => {
    const questions = [question('Q1', '未回答'), question('Q2', '確定'), broken('Q3')]
    let state = reconcile(null, 'i1', questions, none)
    state = { ...toggled(state, 'Q1'), aboutOpen: true }
    // 同じ並び、新しく作り直した並び、同じ側の中の変化、unsaved だけの変化
    expect(reconcile(state, 'i1', questions, none)).toBe(state)
    expect(reconcile(state, 'i1', [question('Q1', '未回答'), question('Q2', '確定'), broken('Q3')], none)).toBe(state)
    expect(reconcile(state, 'i1', [question('Q1', '回答済'), question('Q2', '取り下げ'), broken('Q3')], none)).toBe(state)
    expect(reconcile(state, 'i1', questions, new Set(['Q1', 'Q2']))).toBe(state)
  })

  it('変わる所があれば新しい状態を返し、渡された状態は書き換えない', () => {
    const state = reconcile(null, 'i1', [question('Q1', '回答済')], none)
    const snapshot = structuredClone(state)
    const next = reconcile(state, 'i1', [question('Q1', '確定')], none)
    expect(next).not.toBe(state)
    expect(state).toEqual(snapshot)
  })

  it('空の並びでも状態を作る', () => {
    expect(reconcile(null, 'i1', [], none)).toEqual({ interview: 'i1', open: {}, settled: {}, aboutOpen: false })
  })
})

describe('toggled / opened (手の開閉)', () => {
  const base = (): OpenState => reconcile(null, 'i1', [question('Q1', '未回答'), question('Q2', '確定'), question('Q3', '回答済')], none)

  it('toggled は 1 問だけ反転し、ほかは変えない (5.5)', () => {
    const state = base()
    const closed = toggled(state, 'Q1')
    expect(closed.open).toEqual({ Q1: false, Q2: false, Q3: true })
    expect(closed.settled).toBe(state.settled)
    expect(toggled(closed, 'Q1').open).toEqual(state.open)
    expect(toggled(state, 'Q2').open).toEqual({ Q1: true, Q2: true, Q3: true })
  })

  it('toggled は状態に無い番号なら同じ参照を返す', () => {
    const state = base()
    expect(toggled(state, 'Q9')).toBe(state)
    expect(toggled(state, 'toString')).toBe(state)
  })

  it('opened は 1 問だけ開き、ほかは変えない (5.2, 5.5)', () => {
    const state = toggled(base(), 'Q3')
    const next = opened(state, 'Q2')
    expect(next.open).toEqual({ Q1: true, Q2: true, Q3: false })
  })

  it('opened は、すでに開いている質問と、状態に無い番号では同じ参照を返す (5.3)', () => {
    const state = base()
    expect(opened(state, 'Q1')).toBe(state)
    expect(opened(state, 'Q9')).toBe(state)
  })
})

// useQaOpen は回答欄 (components/qa-answers.tsx) だけが使うので、開閉の振る舞いは回答欄の試験 (qa-answers.test.tsx) で確かめる
