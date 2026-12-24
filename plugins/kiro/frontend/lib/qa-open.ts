import { useCallback, useState } from 'react'

import type { QaEntry, QaRecord, QaStatus } from '../api'

/** 決着した質問か(確定・取り下げ) */
export function isSettled(status: QaStatus): boolean {
  return status === '確定' || status === '取り下げ'
}

/** 開閉の状態。メモリだけに置き、保存しない(ページを読み込み直せば初めの状態に戻る) */
export type OpenState = {
  /** どの面談の状態か(QaAnswersState.interview)。変わったら初めの状態に戻す */
  interview: string
  /** 質問の番号 → 開いているか。読める質問だけを持つ */
  open: Readonly<Record<string, boolean>>
  /** 質問の番号 → 最後に見たとき決着していたか。状況の変化を見つけるために覚える */
  settled: Readonly<Record<string, boolean>>
  /** 「面談について」が開いているか */
  aboutOpen: boolean
}

function sameFlags(a: Readonly<Record<string, boolean>>, b: Readonly<Record<string, boolean>>): boolean {
  const keys = Object.keys(a)
  if (keys.length !== Object.keys(b).length) return false
  return keys.every((key) => Object.hasOwn(b, key) && a[key] === b[key])
}

/**
 * 読んだ質問の並びを状態に取り込む。
 * - interview が違えば、すべてを初めて見た質問として扱い、aboutOpen は false にする
 * - 初めて見た質問: 決着していれば閉じ、そうでなければ開く
 * - 決着していない → 決着した: unsaved に含まれなければ閉じ、含まれれば開閉を変えない
 * - 決着した → 決着していない: 開く
 * - 変化が無い質問: 開閉を変えない
 * - 並びから無くなった質問と、読めない質問は、状態から落とす
 * 変わる所が無ければ、渡された state をそのまま返す(同じ参照)
 */
export function reconcile(
  state: OpenState | null,
  interview: string,
  questions: readonly QaEntry[],
  unsaved: ReadonlySet<string>,
): OpenState {
  const known = state !== null && state.interview === interview ? state : null
  const open: Record<string, boolean> = {}
  const settled: Record<string, boolean> = {}
  for (const entry of questions) {
    if (entry.kind !== 'question') continue
    const id = entry.id
    const now = isSettled(entry.status)
    settled[id] = now
    if (known === null || !Object.hasOwn(known.settled, id)) {
      open[id] = !now
    } else if (known.settled[id] === now) {
      open[id] = known.open[id] ?? !now
    } else if (now) {
      // 答えが要る → 決着: 保存できていない入力があれば開閉を変えない。
      // settled はここで「決着した」と覚えるので、後で入力が無くなっても変化としては扱わない
      open[id] = unsaved.has(id) ? (known.open[id] ?? true) : false
    } else {
      open[id] = true
    }
  }
  if (known !== null && sameFlags(open, known.open) && sameFlags(settled, known.settled)) return known
  return { interview, open, settled, aboutOpen: known?.aboutOpen ?? false }
}

/** 1 問の開閉を反転する。状態に無い番号なら state をそのまま返す */
export function toggled(state: OpenState, id: string): OpenState {
  if (!Object.hasOwn(state.open, id)) return state
  return { ...state, open: { ...state.open, [id]: !state.open[id] } }
}

/** 1 問を開く(すでに開いていれば state をそのまま返す)。ほかの質問は変えない */
export function opened(state: OpenState, id: string): OpenState {
  if (!Object.hasOwn(state.open, id) || state.open[id]) return state
  return { ...state, open: { ...state.open, [id]: true } }
}

export type QaOpen = {
  /** 読める質問が開いているか。状態に無い番号は、開いている物として答える */
  isOpen: (id: string) => boolean
  toggle: (id: string) => void
  open: (id: string) => void
  aboutOpen: boolean
  toggleAbout: () => void
}

/**
 * record が null(読み込み中・失敗)の間は、前の状態を保つ。
 * ただし面談が変わった後の読み込み中は、前の面談の状態を出さないよう、空の初めの状態にする。
 * unsaved は、保存できていない入力がある質問の番号の集まり。
 */
export function useQaOpen(interview: string, record: QaRecord | null, unsaved: ReadonlySet<string>): QaOpen {
  const [state, setState] = useState<OpenState | null>(null)
  // 描画の中で取り込み、参照が変わったときだけ置き換える。reconcile が同じ参照を返すので置き換えは止まる
  const next = record !== null
    ? reconcile(state, interview, record.questions, unsaved)
    : state !== null && state.interview === interview ? state : reconcile(state, interview, [], unsaved)
  if (next !== state) setState(next)

  const toggle = useCallback((id: string) => setState((s) => (s === null ? s : toggled(s, id))), [])
  const open = useCallback((id: string) => setState((s) => (s === null ? s : opened(s, id))), [])
  const toggleAbout = useCallback(() => setState((s) => (s === null ? s : { ...s, aboutOpen: !s.aboutOpen })), [])
  const isOpen = useCallback((id: string) => !Object.hasOwn(next.open, id) || next.open[id], [next])

  return { isOpen, toggle, open, aboutOpen: next.aboutOpen, toggleAbout }
}
