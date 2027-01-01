import { setProductIcons } from '../../config/productIcons'
import { isYulloHostname } from '../../config'
import { yulloSocialImage } from '../../config/publicSeo'
import { YulloLoading } from '../../components/YulloLogo'
import { useState, useEffect } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { auraProvider } from '../../services/aura'
import { PublicSpace } from '../../services/aura/types'
import { RefreshPublicProfile } from './components/profileEditing'
import { PublicSpaceExperience } from './PublicSpaceExperience'

export type AuraViewState = 'loading' | 'empty' | 'transitioning' | 'conversation' | 'not-found'

export function PublicYulloLink({ initialSpace = null, unavailable = false }: { unavailable?: boolean; initialSpace?: PublicSpace | null }) {
  const [search] = useSearchParams()
  const { slug, handle, '*': rest } = useParams()
  const publicHandle = [handle || slug, rest].filter(Boolean).join('/')
  const [space, setSpace] = useState<PublicSpace | null>(initialSpace)
  const [viewState, setViewState] = useState<AuraViewState>(initialSpace ? 'empty' : 'loading')

  useEffect(() => {
    if (!isYulloHostname() || viewState === 'loading') return
    // A shared link can be crawled even when it is absent from the sitemap.
    const robots = document.head.querySelector<HTMLMetaElement>('meta[name="robots"]')
    if (robots) {
      robots.content = viewState !== 'not-found' && space?.discoverable === true
        ? 'index, follow' : 'noindex, nofollow'
    }
  }, [space, viewState])

  useEffect(() => {
    if (!space || viewState === 'not-found') return
    // Short handles can resolve to Yullo on the shared host after RouteSeo runs.
    // Only use the server's public projection, never owner preview/draft fields.
    const title = `${space.displayName} — Yullo`
    const description = space.description || 'Ask questions about this profile on Yullo.'
    document.title = title
    const tags = [
      ['name', 'description', description], ['name', 'author', 'Yullo'],
      ['name', 'theme-color', '#FFFC00'], ['property', 'og:site_name', 'Yullo'],
      ['property', 'og:title', title], ['property', 'og:description', description],
      ['property', 'og:url', window.location.origin + window.location.pathname],
      ['property', 'og:image', yulloSocialImage],
      ['name', 'twitter:card', 'summary_large_image'], ['name', 'twitter:title', title],
      ['name', 'twitter:description', description], ['name', 'twitter:image', yulloSocialImage],
    ]
    for (const [attribute, key, content] of tags) {
      let tag = document.head.querySelector<HTMLMetaElement>(`meta[${attribute}="${key}"]`)
      if (!tag) {
        tag = document.createElement('meta')
        tag.setAttribute(attribute, key)
        document.head.appendChild(tag)
      }
      tag.content = content
    }
    setProductIcons(true)
  }, [space, viewState])

  useEffect(() => {
    if (initialSpace) {
      setSpace(initialSpace)
      setViewState('empty')
      return
    }

    if (unavailable || !publicHandle) {
      setViewState('not-found')
      return
    }

    let isMounted = true
    const fetchSpace = async () => {
      try {
        const data = await auraProvider.getPublicSpace(publicHandle)
        if (!isMounted) return
        if (data) {
          setSpace(data)
          setViewState('empty')
        } else {
          setViewState('not-found')
        }
      } catch (error) {
        if (!isMounted) return
        setViewState('not-found')
      }
    }
    fetchSpace()

    return () => { isMounted = false }
  }, [initialSpace, publicHandle, unavailable])

  if (viewState === 'loading') return <YulloLoading />

  if (viewState === 'not-found' || !space) {
    return (
      <div className="min-h-screen bg-[#F6F7F8] flex flex-col items-center justify-center font-sans text-gray-900">
        <div className="w-16 h-16 rounded-full bg-gray-100 flex items-center justify-center text-gray-400 font-bold text-2xl mb-6">
          ?
        </div>
        <h1 className="text-2xl font-bold mb-2">Space not found</h1>
        <p className="text-gray-500">This Yullo link doesn't exist or isn't public.</p>
      </div>
    )
  }

  // Refresh from the public projection so a private editor response never enters the visitor view.
  async function refreshProfile(previous: PublicSpace) {
    const next = await auraProvider.getPublicSpace(previous.handle)
    if (!next || next.id !== previous.id) throw new Error('Profile unavailable')
    setSpace(current => current?.id === next.id ? next : current)
  }
  return <RefreshPublicProfile.Provider value={refreshProfile}>
    <PublicSpaceExperience key={space.id || space.handle} space={{ ...space, sharePath: space.isSubspace ? publicHandle : space.handle }} openHistory={search.get('history') === '1'} />
  </RefreshPublicProfile.Provider>
}
