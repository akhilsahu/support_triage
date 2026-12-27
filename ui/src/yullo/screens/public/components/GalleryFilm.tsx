import { useState } from 'react'
import { GalleryViewer } from './GalleryViewer'
import type { GalleryVideo } from '../../../services/aura/types'

function timeLabel(seconds: number) {
  const total = Math.floor(seconds)
  const minutes = Math.floor(total / 60)
  return `${minutes}:${String(total % 60).padStart(2, '0')}`
}

export function GalleryFilm({ film }: { film: GalleryVideo }) {
  const [duration, setDuration] = useState<number>()
  return (
    <div className="relative w-full overflow-hidden bg-black text-white">
      <video src={film.url} poster={film.poster || undefined} playsInline preload="metadata"
        aria-hidden="true" className="block aspect-video w-full object-contain"
        onDurationChange={event => {
          const value = event.currentTarget.duration
          setDuration(Number.isFinite(value) && value > 0 ? value : undefined)
        }} />
      <GalleryViewer title={film.title} src={film.poster} film={film} duration={duration ? timeLabel(duration) : undefined} />
    </div>
  )
}
