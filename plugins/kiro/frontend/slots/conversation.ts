import { useEffect, useSyncExternalStore } from 'react'

import type { ChatPanelProps } from '@/plugin-host/types'
import { fetchConversationKiro, fetchSpecs, type QaCandidate } from '../api'

/** 出来事の番号が変わってから取り直すまで待つ時間。続けて届いた出来事は 1 回の取り直しにまとめる */
export const REFETCH_DELAY_MS = 400

/**
 * 会話の QA の記録とリンクにするスペック。
 * qas は QA のボタンの候補を開く順に並べた物 (未回答のある物が先)。先頭を QA のボタンと要約の文に使う。
 * specs は、この会話が進めているスペック (サーバーが進めている会話の記録から決める)。
 * agent は、作業用フォルダが残っている会話の id (スペックをその写しで開く)。終了したら付けない。
 */
export type ConversationView = {
  qas: QaCandidate[]
  specs: string[]
  agent?: string
}

type Entry = {
  value: ConversationView | null
  /** 最後に頼まれた出来事の番号。undefined はまだ 1 度も読んでいない */
  revision?: number
  timer?: ReturnType<typeof setTimeout>
  controller?: AbortController
  /** 実在するスペックの名前を、どのプロジェクト・読み先・候補について取ったか。候補が変わらなければ取り直さない */
  existing?: { key: string; names: Set<string> | null }
  listeners: Set<() => void>
  /** 開いている会話の画面でこの覚えを使っているフックの数。0 になったら次に開いたときすぐ読む */
  users: number
}

// 同じ会話の Toggle・useSummary は、この覚えを共有する (会話ごとに 1 つの取り直し)
const entries = new Map<string, Entry>()

function entryFor(sessionId: string): Entry {
  let entry = entries.get(sessionId)
  if (!entry) {
    entry = { value: null, listeners: new Set(), users: 0 }
    entries.set(sessionId, entry)
  }
  return entry
}

function publish(entry: Entry, value: ConversationView) {
  entry.value = value
  for (const listener of entry.listeners) listener()
}

async function existingSpecs(entry: Entry, project: string, specs: string[], agent: string | undefined, signal: AbortSignal) {
  if (!specs.length) return []
  const key = [project, agent ?? '', ...specs].join('\n')
  if (entry.existing?.key !== key) {
    const names = await fetchSpecs(project, signal, agent).then((list) => new Set(list.map((s) => s.name)), () => null)
    if (signal.aborted) return null
    entry.existing = { key, names }
  }
  const names = entry.existing.names
  return names ? specs.filter((name) => names.has(name)) : []
}

async function load(sessionId: string, project: string) {
  const entry = entryFor(sessionId)
  entry.controller?.abort()
  const controller = new AbortController()
  entry.controller = controller
  const { signal } = controller
  try {
    const kiro = await fetchConversationKiro(sessionId, signal)
    if (signal.aborted) return
    const agent = kiro.worktree_agent ?? undefined
    const specs = await existingSpecs(entry, project, kiro.specs, agent, signal)
    if (specs === null || signal.aborted) return
    publish(entry, { qas: kiro.qas, specs, agent })
  } catch {
    // 読めなかったときは前の値を保つ。次の出来事で取り直す
  }
}

function request(sessionId: string, project: string, revision: number) {
  const entry = entryFor(sessionId)
  if (entry.revision === revision) return
  const first = entry.revision === undefined
  entry.revision = revision
  clearTimeout(entry.timer)
  if (first) {
    void load(sessionId, project)
    return
  }
  entry.timer = setTimeout(() => void load(sessionId, project), REFETCH_DELAY_MS)
}

/**
 * 会話の QA とスペックと未回答の数。会話ごとに 1 つの取り直しを共有し、会話を開くたびにすぐ読み、
 * 出来事の番号 (revision) が変わったら 400 ms 待って取り直す。読めるまでは null
 */
export function useConversationKiro({ sessionId, project, revision }: Pick<ChatPanelProps, 'sessionId' | 'project' | 'revision'>) {
  const entry = entryFor(sessionId)
  const value = useSyncExternalStore(
    (listener) => {
      entry.listeners.add(listener)
      return () => { entry.listeners.delete(listener) }
    },
    () => entry.value,
  )
  // 会話の画面を開くたびの出来事の番号は 0 から数え直すので、番号の比べだけでは開き直しを見分けられない。
  // 最後のフックが外れたら (会話を離れたら)「まだ読んでいない」に戻し、次に開いたときすぐ読む。
  // この効果は番号の効果より先に書く (同じ描画で、数えてから頼む)
  useEffect(() => {
    const entry = entryFor(sessionId)
    entry.users += 1
    return () => {
      entry.users -= 1
      if (entry.users === 0) {
        clearTimeout(entry.timer)
        entry.revision = undefined
      }
    }
  }, [sessionId])
  useEffect(() => { request(sessionId, project, revision) }, [sessionId, project, revision])
  return value
}

/** テストのため、覚えを空にする */
export function resetConversationKiro() {
  for (const entry of entries.values()) {
    clearTimeout(entry.timer)
    entry.controller?.abort()
  }
  entries.clear()
}
