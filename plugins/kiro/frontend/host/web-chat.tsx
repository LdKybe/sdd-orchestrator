import { useEffect, useState, type ComponentType } from 'react'

import { fetchChatInfo, fetchProjectRunning, sendMessage } from '@/lib/api'
import { useAgentPrefs } from '@/lib/prefs'
import { fetchSpecOwner } from '../api'
import { SpecScreensHostContext, type SpecScreensHost, type SpecTarget } from '../lib/host'

/** 作業の判定を取り直す間隔 (サイドバーの印と同じ) */
const RUNNING_POLL_MS = 5000

async function fetchTarget(project: string, spec: string, agent?: string, signal?: AbortSignal): Promise<SpecTarget | null> {
  const owner = await fetchSpecOwner(project, spec, signal, agent)
  return owner && { session: owner.agent, name: owner.name, orchestrating: owner.orchestrating, ended: owner.ended }
}

/**
 * 会話へ送る。モデルと effort は送り先の会話で選んだ値 (無ければ最後に選んだ値) を使い、尋ねない。作業中でも断られず、
 * 表で動いている作業があればサーバーが裏に回してすぐ読ませる。終了した会話へは送らない
 */
function useSend(target: SpecTarget | null): (text: string) => Promise<boolean> {
  const session = target && !target.ended ? target.session : undefined
  const { model, effort, permission } = useAgentPrefs(session)
  return async (message) => {
    if (session === undefined) return false
    return sendMessage({ message, sessionId: session, model, effort, permission, images: [] }).then(() => true, () => false)
  }
}

/**
 * プロジェクトのどれかの会話が返事を書いているか。5 秒ごとに取り直す。前の取得が終わってから次を待つので、要求は重ならない。
 * 取得に失敗したときは直前の値を保つ (作業の終わりと取り違えない)
 */
function useWorking(project: string): boolean {
  // どのプロジェクトの値かを一緒に持ち、プロジェクトが変わったら前のプロジェクトの値を使わない (最初の取得までは false)
  const [running, setRunning] = useState<{ project: string; value: boolean } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const value = await fetchProjectRunning(project, controller.signal)
        if (!controller.signal.aborted) setRunning({ project, value })
      } catch {
        // 一時的な通信断では直前の値を残す
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, RUNNING_POLL_MS)
      }
    }
    void poll()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [project])
  return running?.project === project && running.value
}

/** 会話の作業用フォルダのブランチの名前。表示のためなので、読めなければ null */
const fetchBranch = (id: string, signal?: AbortSignal): Promise<string | null> =>
  fetchChatInfo(id, signal).then((info) => info.worktree?.branch ?? null, () => null)

/** SpecScreensHost の Web チャットでの実装。会話の口を使ってよいのは、このフォルダと slots だけ */
export const webChatHost: SpecScreensHost = {
  fetchTarget,
  useSend,
  useWorking,
  conversationPath: (target) => `/chat/${target.session}`,
  fetchBranch,
}

/** 画面を Web チャットのつなぎで包む */
export function withWebChat(Page: ComponentType): ComponentType {
  return function WebChatPage() {
    return <SpecScreensHostContext value={webChatHost}><Page /></SpecScreensHostContext>
  }
}
