import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Play, X } from 'lucide-react'
import type { GalleryVideo } from '../../../services/aura/types'

export function GalleryViewer({ title, src, reel, film, duration }: {
  title: string; src?: string | null; reel?: string; film?: GalleryVideo; duration?: string
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)
  const source = film?.sourceUrl || reel || ''
  const instagram = /^https:\/\/www\.instagram\.com\/reel\/[\w-]+\/$/.test(source)
  const video = !!film || instagram
  const label = video ? 'Play' : 'View photo'
  return <>
    <button type="button" aria-label={label + ' · ' + title} aria-haspopup="dialog"
      className="absolute inset-0 z-10 grid h-full w-full cursor-pointer place-items-center focus-visible:outline focus-visible:-outline-offset-4 focus-visible:outline-white"
      onClick={() => { setFailed(false); setOpen(true); dialog.current?.showModal() }}>
      {video && <span className="grid h-12 w-12 place-items-center rounded-full border border-white/70 bg-black/65 text-white"><Play size={21} fill="currentColor" /></span>}
      {duration && <span className="absolute bottom-2 right-2 rounded bg-black/80 px-2 py-1 text-xs text-white">{duration}</span>}
    </button>
    {createPortal(<dialog ref={dialog} aria-label={video ? 'Video viewer' : 'Photo viewer'}
      onClose={() => setOpen(false)} className="fixed inset-0 m-0 h-[100dvh] max-h-none w-screen max-w-none bg-black p-0 text-white backdrop:bg-black">
      {open && <div className="flex h-full flex-col overscroll-contain">
        <div className="flex shrink-0 items-center gap-3 p-2 pl-4">
          <p className="min-w-0 flex-1 truncate text-sm">{title}</p>
          {source && /^https:\/\//.test(source) && <a href={source} target="_blank" rel="noopener noreferrer"
            className="shrink-0 text-sm underline underline-offset-4">{instagram ? 'Open Instagram ↗' : 'Watch at source ↗'}</a>}
          <button type="button" aria-label="Close viewer" className="grid h-11 w-11 place-items-center rounded-full bg-white/15" onClick={() => dialog.current?.close()}><X size={22}/></button>
        </div>
        <div className="min-h-0 flex-1" onClick={e => { if (e.target === e.currentTarget) dialog.current?.close() }}>
          {film && !failed ? <video src={film.url} poster={src || undefined} autoPlay controls playsInline onError={() => setFailed(true)}
            aria-label={title} className="h-full w-full object-contain" />
            : instagram ? <iframe src={source + 'embed/'} title={title} allow="fullscreen; encrypted-media; autoplay" allowFullScreen
              className="mx-auto block h-full w-full max-w-[min(100vw,54dvh)] border-0 bg-white" />
            : film ? <p className="p-5 text-center">This video couldn’t play here. Try the original link above.</p>
            : <img src={src || undefined} alt={title} className="h-full w-full object-contain" />}
        </div>
      </div>}
    </dialog>, document.body)}
  </>
}
