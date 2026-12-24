import type { ChatPanelProps } from '@/plugin-host/types'
import { useConversationKiro } from './conversation'

/** 入力欄の上の行を畳んだときの要約の文。本体の会話の画面にあったときと同じ言い方 */
export function useQaSummary(props: ChatPanelProps): string[] {
  const view = useConversationKiro(props)
  if (!view) return []
  const items: string[] = []
  const [qa] = view.qas
  if (qa) items.push(qa.unanswered ? `QA 未回答 ${qa.unanswered}` : 'QA')
  if (view.specs.length > 0) items.push(`スペック ${view.specs.length}`)
  return items
}
