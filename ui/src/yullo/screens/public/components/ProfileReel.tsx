import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Maximize2, Play } from 'lucide-react'
import jacketReel from '../../../assets/landing/jacket-reel.mp4'
import type { PublicSpace } from '../../../services/aura/types'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import { MediaViewer } from './MediaViewer'
import { openPreviewLink } from './ProfileLinks'
import { reelUrl } from '../../appearance/presentation/profileReel'

export function ProfileReel({ space, poster }: { space: PublicSpace; poster?: string }) {
  const reel = space.presentationConfig?.profileReel
  const source = reelUrl(reel?.url || '')
  const preview = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState<HTMLButtonElement | null>(null)
  const instagram = source?.hostname === 'www.instagram.com' || source?.hostname === 'instagram.com'
  // Yullo's own published reel has a local copy. Other accounts keep their own source.
  const local = instagram && source?.pathname.split('/')[2] === 'DhlbNbcpiqi'
  const film = space.galleryVideos?.find(row => row.sourceUrl === source?.href &&
    (!space.presentationConfig?.galleryVideoIds || space.presentationConfig.galleryVideoIds.includes(row.id)))
  const video = local ? jacketReel : safeUrl(film?.url) || (!instagram ? source?.href : undefined)
  const thumbnail = safeUrl(film?.poster) || poster
  useEffect(() => {
    const movie = preview.current
    if (!movie || playing || !local) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    const stop = () => movie.pause()
    const start = () => {
      if (reduced.matches) stop()
      else void movie.play().catch(stop)
    }
    start()
    reduced.addEventListener('change', start)
    return () => { stop(); reduced.removeEventListener('change', start) }
  }, [local, playing])
  if (!source || !reel) return null
  const body = <>
    <span className="yp-reel-photo">
      {local ? <video ref={preview} muted playsInline preload="metadata" poster={thumbnail} src={video}
        onTimeUpdate={e => {
          if (e.currentTarget.currentTime >= 4) {
            e.currentTarget.pause()
            e.currentTarget.currentTime = 0.5
          }
        }} />
        : thumbnail && <img src={thumbnail} alt="" referrerPolicy="no-referrer" />}
      <i><Play size={16} fill="currentColor" /></i>
    </span>
    <span className="yp-reel-copy">
      <small>{video ? 'Tap to watch' : 'Watch on Instagram'}</small>
      <strong>{reel.caption}</strong>
    </span>
    {video ? <Maximize2 size={18} /> : <ArrowUpRight size={20}/>}
  </>
  if (!video) return <a className="yp-reel" href={source.href} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}>{body}</a>
  return <>
    <button className="yp-reel" type="button" aria-haspopup="dialog"
      onClick={e => setPlaying(e.currentTarget)}>{body}</button>
    {playing && <MediaViewer trigger={playing} onClose={() => setPlaying(null)} title={reel.caption}
      label={reel.caption} closeLabel="Close video" image={thumbnail} video={video} source={source.href} />}
  </>
}
