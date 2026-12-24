import { FileText } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { specPath } from '../lib/specs'

/**
 * 会話の画面の入力欄の上の行に出す、この会話が進めているスペックへのリンク。
 * agent (会話の id) を渡すと、リンクにも付けて、その会話の作業用フォルダの写しを開く。無ければ何も描かない
 */
export function SpecLinks({ project, specs, agent, rowItem }: {
  project: string
  specs: string[]
  agent?: string
  rowItem?: { 'data-row-item': '' }
}) {
  if (!specs.length) return null
  return (
    <nav {...rowItem} aria-label="この会話のスペック" className="mt-1 flex min-w-0 flex-wrap gap-1">
      {specs.map((name) => (
        <Button key={name} asChild size="xs" variant="outline" className="max-w-full min-w-0 shrink">
          <Link to={specPath(project, name, undefined, agent)}>
            <FileText aria-hidden="true" />
            <span className="truncate">スペック: {name}</span>
          </Link>
        </Button>
      ))}
    </nav>
  )
}
