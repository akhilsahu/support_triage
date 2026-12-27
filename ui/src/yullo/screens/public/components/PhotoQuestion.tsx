import { useContext, useRef, useState, type ReactNode } from 'react'
import { MessageCircle, X } from 'lucide-react'
import type { AuraMessage, PublicSpace, ReaderSelection } from '../../../services/aura/types'
import { ReaderChat } from './ReaderPage'

export function photoSelection(sourceId: string): ReaderSelection {
  return { sourceId, page: 1, version: 1, rotation: 0, box: [0, 0, 1, 1] }
}

export function publishedPhoto(space: PublicSpace, key: string) {
  if (!space.presentationConfig?.sections.some(s => s.type === 'portfolio' && s.visible)) return
  const section = space.landingContent?.sections.find(s => s.type === 'portfolio')
  const ids = space.presentationConfig.galleryVideoIds ?? section?.galleryVideoIds
  if (key.startsWith('film:')) {
    return space.galleryVideos?.find(v => 'film:' + v.id === key && (!ids || ids.includes(v.id)))?.poster
  }
  return section?.items.find(i => i.source === 'grounded' && 'item:' + i.key === key)?.imageUrl
}

export function recentPhotos(space: PublicSpace, messages: AuraMessage[]) {
  if (space.ownerPreview) return []
  for (const message of messages.slice(-6).reverse()) {
    if (message.selection) break
    const gallery = message.ui.find(node => node.type === 'publishedWorks')
    if (gallery?.type === 'publishedWorks') return gallery.keys.flatMap(key => {
      const src = publishedPhoto(space, key)
      return src?.startsWith('https://') ? [{ key, src }] : []
    })
  }
  return []
}

export function PhotoQuestion({ photoKey, src, title, children }: {
  photoKey: string; src: string; title: string; children?: ReactNode
}) {
  const chat = useContext(ReaderChat)
  const dialog = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const [question, setQuestion] = useState('')
  if (!chat || chat.preview || !src.startsWith('https://')) return <>{children}</>
  const poster = photoKey.startsWith('film:')
  const label = poster ? 'Ask about this cover' : 'Ask about this photo'
  return <>
    <button type="button" aria-label={label + ' · ' + title} aria-haspopup="dialog"
      className={children ? 'relative block w-full self-start cursor-pointer overflow-hidden rounded-lg' : 'inline-flex min-h-10 items-center gap-1 rounded-full bg-black/70 px-3 text-xs font-medium text-white'}
      onClick={() => { dialog.current?.showModal(); input.current?.focus() }}>
      {children}
      <span className={children ? 'absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-full bg-black/70 px-3 py-2 text-xs font-medium text-white' : 'inline-flex items-center gap-1'}>
        <MessageCircle size={15} />{poster ? 'Ask about cover' : 'Ask Aura'}
      </span>
    </button>
    <dialog ref={dialog} aria-label={label} className="m-auto w-[min(92vw,30rem)] max-h-[90dvh] rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-4 text-[var(--presentation-text)] backdrop:bg-black/60">
      <div className="mb-3 flex items-center justify-between gap-2">
        <strong>{label}</strong>
        <button type="button" className="p-2" aria-label="Close photo" onClick={() => dialog.current?.close()}><X size={20}/></button>
      </div>
      <img src={src} alt={title} loading="lazy" className="mx-auto max-h-[48dvh] max-w-full rounded-xl object-contain"/>
      <form className="mt-4 flex gap-2" onSubmit={e => {
        e.preventDefault()
        if (!question.trim() || chat.busy) return
        dialog.current?.close()
        chat.send(question.trim(), photoSelection(photoKey))
        setQuestion('')
      }}>
        <input ref={input} aria-label="Question about photo" placeholder="What’s happening here?" maxLength={500} value={question}
          onChange={e => setQuestion(e.target.value)} className="min-w-0 flex-1 rounded-xl border border-[var(--presentation-border)] bg-[var(--presentation-canvas)] px-3 py-3 text-base focus:outline-[var(--presentation-accent)]"/>
        <button disabled={chat.busy || !question.trim()} className="rounded-xl bg-[var(--presentation-accent)] px-4 font-semibold text-[var(--presentation-accent-contrast)] disabled:opacity-50">Send</button>
      </form>
    </dialog>
  </>
}
