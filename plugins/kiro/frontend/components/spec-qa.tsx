import { useState } from 'react'

import { QaBody, QaSendBar } from './qa-answers'
import { WorkingSpecLink } from './spec-problem'
import { fetchSpec, MovedError } from '../api'
import { useSpecScreensHost } from '../lib/host'
import { noticeText } from '../lib/notify'
import { projectQaSource, type QaSource } from '../lib/qa'
import { useQaAnswers } from '../lib/qa-answers'
import { workAgent } from '../lib/specs'
import { useSpecTarget, type TargetState } from '../lib/target'
import { cn } from '@/lib/utils'

/** 送り先を決められないときの、足元の理由。どれも送信を押せなくする (保存は動く) */
const TARGET_LOADING_REASON = '送り先の会話を調べています…'
const NO_TARGET_REASON = 'このスペックの担当の会話が無いため、送れません。回答は保存されます。'
const ENDED_TARGET_REASON = 'このスペックの担当の会話が終了しているため、送れません。回答は保存されます。'
const TARGET_FAILED_REASON = '送り先の会話を取得できなかったため、送れません。回答は保存されます。'

function disabledReason(state: TargetState): string | undefined {
  if (state.status === 'loading') return TARGET_LOADING_REASON
  if (state.status === 'failed') return TARGET_FAILED_REASON
  if (!state.target) return NO_TARGET_REASON
  if (state.target.ended) return ENDED_TARGET_REASON
  return undefined
}

/**
 * スペックの画面の QA の枠。回答欄と状態の管理は共通の部品 (qa-answers) をプロジェクトの相手で使う。
 * エージェントの作業中も回答欄と送信は使える。作業が終わったら、共通の部品が QA ファイルを読み直す
 * (working が true から false に変わったときの取り直し)。
 * 送信は、スペックを進めている会話へ送る。送れても会話の画面には移らず、送信の帯の送り先の行を
 * 「送信しました(送り先: 名前)」に替える。次に「回答を送信」を押したら、その知らせを消す。
 * 会話の仕組みが無い環境では、送信のボタンは保存だけを行い、「記録しました」と出す。
 * 開いたあとに作業のフォルダが変わって保存を断られたら、今の場所を引いてリンクを出す。pathOf は、その場所 (agent。本体なら
 * undefined) の QA を開くアドレス
 */
export function SpecQa({ project, spec, agent, pathOf }: {
  project: string; spec: string; agent?: string; pathOf: (agent?: string) => string
}) {
  const host = useSpecScreensHost()
  const hasConversations = host.conversationPath !== undefined
  const working = host.useWorking(project)
  const state = useSpecTarget(project, spec, agent)
  // 送れる会話だけを送り先にする (終了した会話は送り先にしない)
  const target = state.status === 'loaded' && state.target && !state.target.ended ? state.target : null
  const sendTo = host.useSend(target)
  // 送れた知らせ: どのスペックで、どの送り先へ送れたか。スペックや送り先が変わったら出さない
  const sentKey = JSON.stringify([project, spec, agent ?? '', target?.session ?? ''])
  const [sent, setSent] = useState<string | null>(null)
  const isSent = sent === sentKey

  // 共通の部品の手順 (未保存の保存 → 読み直し → 文面) のあとに呼ばれる。
  // 失敗 (会話が無い・通信断など) は false を返し、足元に「送れませんでした」が出る。回答は保存済みなので、もう一度押せる
  async function onSend(message: string) {
    if (hasConversations && !(target && await sendTo(noticeText(target, spec, message)))) return false
    setSent(sentKey)
    return true
  }

  const written = projectQaSource(project, spec, agent)
  const [moved, setMoved] = useState<{ key: string; to: string } | null>(null)
  const source: QaSource = {
    ...written,
    save: (...args) => written.save(...args).then((result) => {
      setMoved(null)
      return result
    }, async (error: unknown) => {
      if (error instanceof MovedError) {
        const now = await fetchSpec(project, spec, undefined, agent).catch(() => null)
        if (now) setMoved({ key: written.key, to: pathOf(workAgent(now.work)) })
      }
      throw error
    }),
  }

  const answers = useQaAnswers({
    source, working, onSend,
    sendDisabledReason: hasConversations ? disabledReason(state) : undefined,
  })
  // 「回答を送信」を押したら、前の「送信しました」を消す (保存の失敗や送信の失敗のときに残さない)
  const qa = { ...answers, send: () => { setSent(null); return answers.send() } }

  return <div className="flex min-w-0 flex-col">
    {/* 区切りの無い長い語は折り返し、枠を横にスクロールさせない。表の中は通常の折り返しに戻す */}
    <div className={cn('min-w-0 space-y-3 overflow-x-hidden py-3',
      '[overflow-wrap:anywhere] [&_table]:[overflow-wrap:normal] [&_:is(th,td)]:min-w-[7em]')}>
      <QaBody state={qa} />
    </div>
    {/* 足元の送信の帯は、スクロールしても画面の下に留める (本文が透けないよう、帯は背景を持つ) */}
    <div className="sticky bottom-0 z-10 bg-background">
      {moved?.key === written.key && <div role="alert" className="border-t px-3 py-2"><WorkingSpecLink to={moved.to} /></div>}
      <QaSendBar state={qa}>
        <SendTo name={target?.name} sent={isSent} />
      </QaSendBar>
    </div>
  </div>
}

/** 送り先の行。送れたら知らせに替える。送り先の会話が無ければ、送れたとき (会話の無い環境) だけ「記録しました」と出す */
function SendTo({ name, sent }: { name?: string; sent: boolean }) {
  const line = 'text-xs text-muted-foreground [overflow-wrap:anywhere]'
  if (name === undefined) return sent ? <p role="status" className={line}>記録しました</p> : null
  const strong = <span className="font-medium text-foreground">{name}</span>
  return sent
    ? <p role="status" className={line}>送信しました(送り先: {strong})</p>
    : <p className={line}>送り先: {strong}</p>
}
