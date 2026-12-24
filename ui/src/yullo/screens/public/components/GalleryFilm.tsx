import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Play, X } from 'lucide-react'
import type { GalleryVideo } from '../../../services/aura/types'

function timeLabel(seconds: number) {
  const total = Math.floor(seconds)
  const minutes = Math.floor(total / 60)
  return `${minutes}:${String(total % 60).padStart(2, '0')}`
}

export function GalleryFilm({ film }: { film: GalleryVideo }) {
  const player = useRef<HTMLVideoElement>(null)
  const [duration, setDuration] = useState<number>()
  const [started, setStarted] = useState(false)
  const [failed, setFailed] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const [embedOpen, setEmbedOpen] = useState(false)
  const instagram = /^https:\/\/www\.instagram\.com\/reel\/[a-zA-Z0-9_-]+\/$/.test(film.sourceUrl)
  function openEmbed() {
    setEmbedOpen(true)
    dialog.current?.showModal()
  }
  function play() {
    if (failed && instagram) return openEmbed()
    void player.current?.play().catch(() => {
      setFailed(true)
      if (instagram) openEmbed()
    })
  }
  return (
    <div className="relative w-full overflow-hidden bg-black text-white">
      {failed && instagram && film.poster ? (
        <img src={film.poster} alt="" className="block aspect-video w-full object-cover" />
      ) : <video ref={player} src={film.url} poster={film.poster || undefined} playsInline
        preload="metadata" controls={started} aria-label={film.title}
        className="block aspect-video w-full object-contain"
        onDurationChange={event => {
          const value = event.currentTarget.duration
          setDuration(Number.isFinite(value) && value > 0 ? value : undefined)
        }}
        onPlay={() => setStarted(true)} onEnded={() => setStarted(false)}
        onError={() => { setStarted(false); setFailed(true) }} />}
      {failed && !instagram ? (
        <a href={film.sourceUrl} target="_blank" rel="noopener noreferrer"
          className="absolute inset-0 grid place-items-center bg-black/75 underline">Watch at source ↗</a>
      ) : !started && (
        <button type="button" aria-label={`Play ${film.title}`}
          onClick={play}
          className="absolute inset-0 grid place-items-center bg-black/20 focus-visible:outline focus-visible:-outline-offset-4">
          <span className="grid h-12 w-12 place-items-center rounded-full border border-white/70 bg-black/65">
            <Play size={21} fill="currentColor" aria-hidden="true" />
          </span>
          {duration !== undefined && <span className="absolute bottom-2 right-2 rounded bg-black/80 px-2 py-1 text-xs tabular-nums">{timeLabel(duration)}</span>}
        </button>
      )}
      {instagram && createPortal(
        <dialog ref={dialog} aria-label="Instagram reel" onClose={() => setEmbedOpen(false)}
          className="fixed inset-0 m-auto w-[min(28rem,95vw)] rounded-xl bg-white text-black backdrop:bg-black/70">
          {embedOpen && <>
            <div className="flex items-center justify-between gap-3 px-4 py-2">
              <a href={film.sourceUrl} target="_blank" rel="noopener noreferrer" className="text-sm underline">View on Instagram</a>
              <button type="button" onClick={() => dialog.current?.close()} aria-label="Close reel" className="p-2"><X size={20} /></button>
            </div>
            <iframe title={film.title} src={film.sourceUrl + 'embed/'} allow="fullscreen; encrypted-media"
              className="block h-[min(78dvh,46rem)] w-full border-0" />
          </>}
        </dialog>, document.body)}
    </div>
  )
}
