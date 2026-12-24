import { MessageSquareText } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import type { ChatPanelProps } from '@/plugin-host/types'
import { SpecLinks } from '../components/spec-links'
import { qaPath } from '../lib/specs'
import { useConversationKiro } from './conversation'

/**
 * 入力欄の上の行: この会話が進めているスペックへのリンクと、QA に答える画面へ移る「QA」のボタン。
 * ボタンの行き先は候補の先頭 (未回答のある QA が先)。担当の会話が作業用フォルダで動いていれば、その写しの QA を開く。
 * QA の記録もスペックも無い会話では何も描かない
 */
export function QaToggle(props: ChatPanelProps & { rowItem: { 'data-row-item': '' } }) {
  const view = useConversationKiro(props)
  if (!view || (!view.qas.length && !view.specs.length)) return null
  const [qa] = view.qas
  return (
    <>
      <SpecLinks project={props.project} specs={view.specs} agent={view.agent} rowItem={props.rowItem} />
      {qa && (
        <Button {...props.rowItem} asChild size="xs" variant="outline" className="mt-1 shrink-0">
          <Link to={qaPath(props.project, qa.name, qa.agent ?? undefined)}
            aria-label={qa.unanswered > 0 ? `QA を開く(未回答 ${qa.unanswered})` : 'QA を開く'}>
            <MessageSquareText aria-hidden="true" />QA
            {qa.unanswered > 0 && <span aria-hidden="true"
              className="rounded-full bg-primary px-1.5 text-[0.625rem] leading-4 font-medium text-primary-foreground tabular-nums">
              {qa.unanswered}
            </span>}
          </Link>
        </Button>
      )}
    </>
  )
}
