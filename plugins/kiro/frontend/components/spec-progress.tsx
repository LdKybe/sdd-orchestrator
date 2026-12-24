import type { SpecApprovals, SpecSummary, SpecTasks } from '../api'
import { formatUpdated } from '@/lib/format'
import { phaseLabel } from '../lib/specs'

const APPROVALS: [keyof SpecApprovals, string][] = [['requirements', '要件'], ['design', '設計'], ['tasks', 'タスク']]
// 小さな変更は設計とタスクを書かないので、承認は要件だけを出す
const SMALL_APPROVALS = APPROVALS.slice(0, 1)

function tasksLabel(tasks: SpecTasks): string {
  if (tasks.state === 'none') return 'タスクなし'
  if (tasks.state === 'unknown') return '不明'
  return `${tasks.done} / ${tasks.total}`
}

/** スペックの進み具合を 1 行で出す。狭い幅では項目ごとに折り返す。状態は色ではなく文言で見分ける */
export function SpecProgress({ spec }: { spec: SpecSummary }) {
  const { approvals } = spec
  // spec.json が読めないとき (approvals が null) は、段階も「不明」にする
  const phase = approvals ? phaseLabel(spec.phase) : '不明'
  const small = spec.change_size === 'small'
  return (
    <ul aria-label="進み具合" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
      <li><span data-label>段階</span> <span className="font-medium text-foreground">{phase}</span></li>
      <li>
        <span data-label>承認</span>
        {(small ? SMALL_APPROVALS : APPROVALS).map(([key, label]) => (
          <span key={key}>
            {' '}{label}{' '}
            <span className={approvals?.[key] ? 'font-medium text-foreground' : undefined}>
              {approvals ? (approvals[key] ? '済' : '未') : '不明'}
            </span>
          </span>
        ))}
      </li>
      {small ? (
        // 文の中でも折り返せるように、幅を縮められる項目にする
        <li className="min-w-0"><span data-label>規模</span> <span className="text-foreground">小さな変更（設計とタスクは書かない）</span></li>
      ) : (
        <li><span data-label>タスク</span> <span className="text-foreground tabular-nums">{tasksLabel(spec.tasks)}</span></li>
      )}
      <li><span data-label>更新</span> <span className="tabular-nums">{formatUpdated(spec.updated_at)}</span></li>
    </ul>
  )
}
