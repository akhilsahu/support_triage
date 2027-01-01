import { useState } from 'react'
import { MediaViewer } from './MediaViewer'
import { Play } from 'lucide-react'
import type { GalleryVideo } from '../../../services/aura/types'

export function GalleryViewer({ title, src, reel, film, duration }: {
  title: string; src?: string | null; reel?: string; film?: GalleryVideo; duration?: string
}) {
  const [trigger, setTrigger] = useState<HTMLButtonElement | null>(null)
  const source = film?.sourceUrl || reel || ''
  const instagram = /^https:\/\/www\.instagram\.com\/reel\/[\w-]+\/$/.test(source)
  const video = !!film || instagram
  const label = video ? 'Play' : 'View photo'
  return <>
    <button type="button" aria-label={label + ' · ' + title} aria-haspopup="dialog"
      className="absolute inset-0 z-10 grid h-full w-full cursor-pointer place-items-center focus-visible:outline focus-visible:-outline-offset-4 focus-visible:outline-white"
      onClick={e => setTrigger(e.currentTarget)}>
      {video && <span className="grid h-12 w-12 place-items-center rounded-full border border-white/70 bg-black/65 text-white"><Play size={21} fill="currentColor" /></span>}
      {duration && <span className="absolute bottom-2 right-2 rounded bg-black/80 px-2 py-1 text-xs text-white">{duration}</span>}
    </button>
    {trigger && <MediaViewer trigger={trigger} onClose={() => setTrigger(null)} title={title}
      label={video ? 'Video viewer' : 'Photo viewer'} closeLabel="Close viewer"
      image={src} video={film?.url} source={source} embed={instagram} />}
  </>
}
