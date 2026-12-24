import { useState } from 'react'
import { Archive, ArchiveRestore } from 'lucide-react'

import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { archiveSpec, type SpecDetail } from '../api'
import { useSpecAction } from '../lib/spec-action'
import { SpecProblemNote } from './spec-problem'

type ArchiveButtonProps = { project: string; spec: SpecDetail; agent?: string; doc?: string; onChange: (spec: SpecDetail) => void }

/** スペックのアーカイブ (確かめてから行う) と、その取り消し */
export function ArchiveButton({ project, spec, agent, doc, onChange }: ArchiveButtonProps) {
  const [confirming, setConfirming] = useState(false)
  const action = useSpecAction({ project, spec: spec.name, agent, doc, onChange })
  const set = (archived: boolean) => void action.run(() => archiveSpec(project, spec.name, archived, agent))
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-2">
      {spec.archived_at ? (
        <>
          <span className="rounded-md bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">アーカイブ済み</span>
          <Button type="button" size="sm" variant="outline" disabled={action.busy} onClick={() => set(false)}>
            <ArchiveRestore aria-hidden="true" />アーカイブを取り消す
          </Button>
        </>
      ) : (
        <Button type="button" size="sm" variant="outline" disabled={action.busy} onClick={() => setConfirming(true)}>
          <Archive aria-hidden="true" />アーカイブ
        </Button>
      )}
      <SpecProblemNote problem={action.problem} onReload={action.clear} />
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>このスペックをアーカイブしますか</AlertDialogTitle>
            <AlertDialogDescription>
              スペックと QA の一覧に表示されなくなります。「アーカイブ済み」の一覧から開いて、取り消せます。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>キャンセル</AlertDialogCancel>
            <AlertDialogAction onClick={() => set(true)}>アーカイブする</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
