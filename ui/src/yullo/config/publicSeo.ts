import { guideLinks, profileGuidePath, yulloExplore, yulloOrigin, yulloPublicPages, yulloSocialProfiles, type YulloPublicPage } from './publicPages'

type PageKey = 'home' | 'explore' | 'profile-guides' | YulloPublicPage

export const yulloSocialPath = 'yullo/yullo-social.png'
export const yulloSocialImage = `${yulloOrigin}/${yulloSocialPath}`

const titles: Record<PageKey, string> = {
  home: 'Yullo — Create. Share. Tell Your Story.',
  'profile-guides': 'Interactive Profile Examples | Yullo',
  explore: 'Explore Public Profiles | Yullo',
  'custom-spaces': 'Custom Spaces | Set Up a Branded Profile on Yullo',
  'service-pricing': 'How to Set Custom Prices for Service Packages | Yullo',
  'event-details': 'Event Page Setup with Fees and Custom Fields | Yullo',
  'chat-with-your-data': 'Chat with Your Own Data from PDFs, Links and FAQs | Yullo',
  'student-portfolio': 'Student Portfolio Example for a Group Project | Yullo',
  'photography-portfolio': 'Photography Portfolio Example with Packages and Prices | Yullo',
  'travel-itinerary': 'How to Share an Itinerary and Trip Budget | Yullo',
  about: 'How Yullo Works | Interactive Profiles and Portfolios',
  manifesto: 'The Yullo Manifesto | Why We Built Yullo',
  contact: 'Contact Yullo | Help, Feedback and Partnerships',
  privacy: 'Privacy Policy | Yullo',
  terms: 'Terms of Service | Yullo',
}

function pageMeta(key: PageKey) {
  const guide = guideLinks.find(link => link.key === key)
  const path = key === 'profile-guides' ? profileGuidePath : guide?.path ?? (key === 'home' ? '/' : `/yullo/${key}`)
  const canonical = yulloOrigin + path
  const title = titles[key]
  const description = key === 'home'
    ? 'Yullo is a social network where you can share your world, discover people and ideas, and start conversations through interactive profiles.'
    : key === 'profile-guides' ? 'Try a fictional Yullo profile. Ask a student about a team project, a traveller about a trip or a photographer about prices. No sign-in needed.'
    : key === 'explore' ? yulloExplore.description : yulloPublicPages[key].description
  const type = key === 'explore' ? 'CollectionPage' : key === 'about' ? 'AboutPage' : key === 'contact' ? 'ContactPage' : 'WebPage'
  const organization = `${yulloOrigin}/#organization`
  const website = `${yulloOrigin}/#website`
  const structuredData = {
    '@context': 'https://schema.org',
    '@graph': [
      { '@type': 'Organization', '@id': organization, name: 'Yullo', url: `${yulloOrigin}/`,
        logo: `${yulloOrigin}/yullo/apple-touch-icon.png`, sameAs: Object.values(yulloSocialProfiles) },
      { '@type': 'WebSite', '@id': website, name: 'Yullo', alternateName: 'yullo.co', url: `${yulloOrigin}/`, publisher: { '@id': organization } },
      { '@type': type, '@id': `${canonical}#webpage`, url: canonical, name: title, description, isPartOf: { '@id': website } },
    ],
  }
  return { key, path, title, description, canonical, structuredData }
}

export const publicPages = (Object.keys(titles) as PageKey[]).map(pageMeta)
export type PublicPage = ReturnType<typeof pageMeta>

// These aliases also render Yullo pages in App.tsx. A nested profile can have
// the same last segment, so only match complete paths.
const aliases = new Map([
  ['/yullo', '/'], ['/about', '/yullo/about'], ['/what-we-do', '/yullo/manifesto'],
  ['/contact', '/yullo/contact'], ['/privacy', '/yullo/privacy'], ['/terms', '/yullo/terms'],
])

export function resolveYulloPage(pathname: string) {
  const path = pathname.replace(/\/$/, '') || '/'
  const target = aliases.get(path) ?? path
  return publicPages.find(page => page.path === target)
}
