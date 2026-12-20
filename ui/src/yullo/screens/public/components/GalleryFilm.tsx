import { useRef, useState } from 'react'
import { Play } from 'lucide-react'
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
  return (
    <div className="relative w-full overflow-hidden bg-black text-white">
      <video ref={player} src={film.url} poster={film.poster || undefined} playsInline
        preload="metadata" controls={started} aria-label={film.title}
        className="block aspect-video w-full object-contain"
        onDurationChange={event => {
          const value = event.currentTarget.duration
          setDuration(Number.isFinite(value) && value > 0 ? value : undefined)
        }}
        onPlay={() => setStarted(true)} onEnded={() => setStarted(false)}
        onError={() => setFailed(true)} />
      {failed ? (
        <a href={film.sourceUrl} target="_blank" rel="noopener noreferrer"
          className="absolute inset-0 grid place-items-center bg-black/75 underline">Watch at source ↗</a>
      ) : !started && (
        <button type="button" aria-label={`Play ${film.title}`}
          onClick={() => { void player.current?.play().catch(() => setFailed(true)) }}
          className="absolute inset-0 grid place-items-center bg-black/20 focus-visible:outline focus-visible:-outline-offset-4">
          <span className="grid h-12 w-12 place-items-center rounded-full border border-white/70 bg-black/65">
            <Play size={21} fill="currentColor" aria-hidden="true" />
          </span>
          {duration !== undefined && <span className="absolute bottom-2 right-2 rounded bg-black/80 px-2 py-1 text-xs tabular-nums">{timeLabel(duration)}</span>}
        </button>
      )}
    </div>
  )
}
