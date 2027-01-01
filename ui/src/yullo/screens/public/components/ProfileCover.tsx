import { useState } from 'react'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import type { PublicSpace } from '../../../services/aura/types'
import { defaultProfileImagePosition, profileOverlayBioLimit } from '../../appearance/presentation/schema'
import './profile-chat.css'

export function ProfileCover({ space, cover, opening = false }: {
  space: PublicSpace; cover?: string; opening?: boolean
}) {
  const [failed, setFailed] = useState<string>()
  const config = space.presentationConfig
  const visible = config?.hero.visible !== false
  const artwork = visible ? safeUrl(cover) || safeUrl(space.heroAsset?.url) || safeUrl(space.avatarUrl) : undefined
  const Heading = opening ? 'h1' : 'h2'
  const bio = space.description?.trim()
  return (
    <div className="profile-cover">
      {artwork && artwork !== failed
        ? <img src={artwork} alt={space.heroAsset?.altText || ''} referrerPolicy="no-referrer"
            style={{ objectPosition: 'center ' + (config?.profileImagePosition ?? defaultProfileImagePosition) + '%' }} onError={() => setFailed(artwork)} />
        : <svg className="profile-orbits" viewBox="0 0 400 220" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
            <g fill="none" stroke="currentColor" transform="rotate(-31 285 98)">
              <ellipse cx="285" cy="98" rx="180" ry="59" strokeWidth="2" />
              <ellipse cx="285" cy="98" rx="144" ry="47" strokeWidth="16" />
              <ellipse cx="285" cy="98" rx="92" ry="29" strokeWidth="7" />
              <circle cx="285" cy="98" r="16" fill="currentColor" />
            </g>
          </svg>}
      <div className="profile-cover-title">
        <Heading>{space.displayName}</Heading>
        {bio && bio.length <= profileOverlayBioLimit && <p>{bio}</p>}
      </div>
    </div>
  )
}
