import { MessageSquare } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router'

import { Button } from '@/components/ui/button'
import { useSpecScreensHost } from '../lib/host'
import { useSpecTarget } from '../lib/target'

// 狭い画面では道しるべ (flex-1 min-w-0) と分け合って縮み、広がりすぎない (4.1)
const WIDTH = 'max-w-[45%] md:max-w-xs min-w-0 shrink'

/**
 * スペックの画面の見出しの行の「会話に戻る」ボタン (本体の上の帯にあったときと同じ条件と文言)。
 * URL にプロジェクトとスペックの両方があるとき (スペックの書類の画面) だけ描く。会話の仕組みが無い環境では描かない。
 * 移り先は、そのスペックを進めている会話 (終了していても開く。終了した会話は読める)。
 * 本文の読み込みを待たせないよう、描いたあとで取りに行く
 */
export function SpecBackButton() {
  const { project, spec } = useParams()
  const { conversationPath } = useSpecScreensHost()
  // 作業用フォルダの写し (?agent=<id>) を開いているときは、その写しでスペックを確かめる。
  // 指定しないと、本体に無いスペックは 404 になり「会話を取得できません」になる
  const agent = useSearchParams()[0].get('agent') || undefined
  // スペック一覧、steering、会話などの画面では何も描かない (1.3)
  if (project === undefined || spec === undefined || !conversationPath) return null
  return <BackButton project={project} spec={spec} agent={agent} conversationPath={conversationPath} />
}

type BackButtonProps = {
  project: string
  spec: string
  agent?: string
  conversationPath: NonNullable<ReturnType<typeof useSpecScreensHost>['conversationPath']>
}

function BackButton({ project, spec, agent, conversationPath }: BackButtonProps) {
  // 書類 (:doc) の切り替えでは引き直さない (1.4)
  const state = useSpecTarget(project, spec, agent)
  if (state.status === 'loaded' && state.target) {
    const { name } = state.target
    return (
      <Button asChild variant="outline" size="sm" className={WIDTH}>
        {/* 名前は 1 行に省略し、全名は aria-label と title で読めるようにする (2.4、4.2) */}
        <Link to={conversationPath(state.target)} aria-label={`会話に戻る: ${name}`} title={name}>
          <MessageSquare aria-hidden="true" />
          <span className="truncate">{name}</span>
        </Link>
      </Button>
    )
  }

  // 移れないときはリンクにせず、押せないボタンで理由を示す。押しても画面は移らない (3.1〜3.4)
  const { text, label } = DISABLED[state.status]
  return (
    <Button type="button" variant="outline" size="sm" disabled aria-label={label} className={WIDTH}>
      <MessageSquare aria-hidden="true" />
      <span className="truncate">{text}</span>
    </Button>
  )
}

const DISABLED: Record<'loading' | 'loaded' | 'failed', { text: string; label: string }> = {
  loading: { text: '会話を調べています…', label: '会話を調べています…' },
  loaded: { text: '担当の会話なし', label: '会話に戻る: このスペックの担当の会話はありません' },
  failed: { text: '会話を取得できません', label: '会話に戻る: 担当の会話を取得できませんでした' },
}
