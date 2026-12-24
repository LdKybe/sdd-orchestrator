import { useState } from 'react'

import { HttpError } from '@/lib/api'
import { fetchSpec, type SpecDetail } from '../api'
import { specPath, workAgent } from './specs'

/**
 * 画面からの書き込みができなかった理由。stale は、読んだ内容が古い (読み直してもらう)。moved は、仕事が別のフォルダで
 * 進んでいる (to はそのスペックのアドレス)
 */
export type SpecProblem = { kind: 'stale' | 'failed'; text: string } | { kind: 'moved'; to: string }

const FAILED = '記録できませんでした。通信を確認して、もう一度お試しください。'

async function problemOf(error: unknown, project: string, spec: string, doc: string | undefined, agent?: string): Promise<SpecProblem> {
  if (!(error instanceof HttpError)) return { kind: 'failed', text: FAILED }
  if (error.status === 409 && error.detail === 'changed') return { kind: 'stale', text: '要件が更新されました。再読み込みしてください。' }
  if (error.status === 409 && error.detail === 'not_waiting') return { kind: 'stale', text: 'このスペックは、要件の承認を待っていません。再読み込みしてください。' }
  if (error.status === 409 && error.detail === 'moved') {
    // 場所だけを引く。版は取り込まない (読んでいない本文を承認しないように)
    const moved = await fetchSpec(project, spec, undefined, agent).catch(() => null)
    if (moved) return { kind: 'moved', to: specPath(project, spec, doc, workAgent(moved.work)) }
  }
  return { kind: 'failed', text: error.status === 422 && error.detail ? error.detail : FAILED }
}

type Place = { project: string; spec: string; agent?: string; doc?: string; onChange: (spec: SpecDetail) => void }

/** スペックへの書き込みの、途中と失敗の状態。書けたら新しい詳細を onChange に渡して返し、書けなければ null を返す */
export function useSpecAction({ project, spec, agent, doc, onChange }: Place) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<SpecProblem | null>(null)
  async function run(write: () => Promise<SpecDetail>): Promise<SpecDetail | null> {
    setBusy(true)
    setProblem(null)
    try {
      const next = await write()
      onChange(next)
      return next
    } catch (error) {
      setProblem(await problemOf(error, project, spec, doc, agent))
      return null
    } finally {
      setBusy(false)
    }
  }
  return { busy, problem, clear: () => setProblem(null), run }
}
