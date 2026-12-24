import type { SpecWaits } from '../api'

/** スペックが利用者の操作を待っていることの印。待っていなければ何も出さない */
export function WaitBadges({ waits }: { waits: SpecWaits }) {
  const labels = [...(waits.approval ? ['承認待ち'] : []), ...(waits.questions.length > 0 ? ['回答待ち'] : [])]
  if (labels.length === 0) return null
  return (
    <span className="flex flex-wrap gap-1.5">
      {labels.map((label) => (
        <span key={label} className="rounded-md bg-primary px-2 py-0.5 text-xs font-medium text-primary-foreground">{label}</span>
      ))}
    </span>
  )
}
