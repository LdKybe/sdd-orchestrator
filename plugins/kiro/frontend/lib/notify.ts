import { useEffect, useRef, useState } from 'react'

import { useSpecScreensHost, type SpecTarget } from './host'
import { useSpecTarget } from './target'

/**
 * 記録を書いたあとに、進めている会話へ送る文。統括の印のある会話は、決まった合図 (`続き: <スペックの名前>`) だけを受け取り、
 * 記録を自分で読む。ほかの会話には、利用者がした操作と記録の場所を書いた文を送る
 */
export const noticeText = (target: SpecTarget, spec: string, message: string) =>
  target.orchestrating ? `続き: ${spec}` : message

/** 書き込みのあとの知らせの状態。nobody は、進めている会話が無いか、終了している (記録は済んでいる) */
export type Notice = { kind: 'sending' | 'failed' | 'nobody' } | { kind: 'sent'; name: string }

export type Notifier = {
  notice: Notice | null
  /** 記録が書けたあとに呼ぶ。会話の仕組みが無い環境では何もしない */
  notify: (message: string) => Promise<void>
  /** 進めている会話を引き直して、もう一度知らせる */
  retry: () => void
}

/**
 * 画面の書き込みを、スペックを進めている会話へ知らせる。別のスペックに移ったら前の知らせを残さないよう、使う部品に
 * スペックごとの key を付ける
 */
export function useNotifier(project: string, spec: string, agent?: string): Notifier {
  const host = useSpecScreensHost()
  const [attempt, setAttempt] = useState(0)
  const state = useSpecTarget(project, spec, agent, attempt)
  const target = state.status === 'loaded' ? state.target : null
  const send = host.useSend(target)
  const [notice, setNotice] = useState<Notice | null>(null)
  // 相手を引き終わるのを待っている知らせ。id は同じ知らせを 2 度送らないための番号
  const [waiting, setWaiting] = useState<{ id: number; message: string } | null>(null)
  const delivered = useRef(0)
  const latest = useRef('')

  async function deliver(message: string) {
    if (state.status !== 'loaded') return setNotice({ kind: 'failed' })
    if (!target || target.ended) return setNotice({ kind: 'nobody' })
    const sent = await send(noticeText(target, spec, message))
    setNotice(sent ? { kind: 'sent', name: target.name } : { kind: 'failed' })
  }
  const deliverLatest = useRef(deliver)
  useEffect(() => { deliverLatest.current = deliver })

  useEffect(() => {
    if (!waiting || state.status === 'loading' || delivered.current === waiting.id) return
    delivered.current = waiting.id
    void deliverLatest.current(waiting.message)
  }, [waiting, state.status])

  const wait = (message: string) => setWaiting((last) => ({ id: (last?.id ?? 0) + 1, message }))
  return {
    notice,
    notify: async (message) => {
      if (!host.conversationPath) return
      latest.current = message
      setNotice({ kind: 'sending' })
      if (state.status === 'loading') wait(message)
      // 画面を離れても送れるように、相手が分かっていれば待たずに送る
      else await deliver(message)
    },
    retry: () => {
      setNotice({ kind: 'sending' })
      setAttempt((count) => count + 1)
      wait(latest.current)
    },
  }
}
