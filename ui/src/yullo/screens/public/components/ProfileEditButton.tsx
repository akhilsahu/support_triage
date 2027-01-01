import { useContext } from 'react'
import { Pencil } from 'lucide-react'
import { ProfileEditing, type EditTarget } from './profileEditing'

export function ProfileEditButton({ mode, sectionId, label, primary }: EditTarget & { label: string; primary?: boolean }) {
  const editor = useContext(ProfileEditing)
  if (!editor || (!editor.live && (mode === 'identity' || mode === 'links'))) return null
  return <button type="button" className={primary ? 'yp-edit' : 'yp-pencil'} title={label}
    aria-label={label} aria-haspopup="dialog" onClick={() => editor.open({ mode, sectionId })}>
    <Pencil aria-hidden="true" size={14} />{primary && label}
  </button>
}
