import * as React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { StaticRouter } from 'react-router-dom/server.js'
import { YulloLandingContent } from '../components/YulloLandingContent'
import { YulloInfoContent } from '../components/YulloInfoContent'
import { guideProfiles } from '../config/auraExamples'
import { profileGuideIntro, profileGuidePath, yulloExplore, yulloPublicPages } from '../config/publicPages'
import { publicPages, type PublicPage } from '../config/publicSeo'

function pageHead({ title, description, canonical, structuredData }: PublicPage, assets: string[]) {
  return <React.Fragment>
    <title>{title}</title>
    <meta name="description" content={description} />
    <link rel="canonical" href={canonical} />
    <meta property="og:title" content={title} />
    <meta property="og:description" content={description} />
    <meta property="og:url" content={canonical} />
    <meta name="twitter:title" content={title} />
    <meta name="twitter:description" content={description} />
    {assets.map(href => <link key={href} rel={href.endsWith('.css') ? 'stylesheet' : 'modulepreload'} href={href} crossOrigin="anonymous" />)}
    <script id="site-structured-data" type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, '\\u003c') }} />
  </React.Fragment>
}

// Only editorial copy belongs here. The app loads live profiles through the public API.
function pageBody({ key }: PublicPage) {
  return <div id="root">
    <div className={key === 'home' ? 'yullo-marketing y2' : 'yullo-marketing min-h-screen shrink-0 bg-[#F9FBFF] font-instrument text-[#101828]'}>
      <header className={key === 'home' ? 'y2-header justify-between' : 'mx-auto flex max-w-7xl items-center justify-between px-3 py-4 sm:px-6 lg:px-12'}>
        <a href="/" className="inline-flex min-h-11 items-center gap-2 text-2xl font-bold"><img src="/yullo/apple-touch-icon.png" alt="" width="32" height="32" />Yullo</a>
        <a href="/yullo/explore">Explore profiles</a>
      </header>
      {key === 'home' ? <StaticRouter location="/">
        <YulloLandingContent />
      </StaticRouter> : key === 'explore' ? <main id="main-content" className="mx-auto min-h-[70dvh] max-w-2xl px-5 py-12 text-center sm:py-20">
        <p className="text-xs font-semibold uppercase tracking-widest">The Yullo network</p>
        <h1 className="mt-4 font-satoshi text-4xl font-bold leading-tight tracking-tight sm:text-5xl">{yulloExplore.title}</h1>
        <p className="mt-6 text-lg leading-relaxed text-slate-600">{yulloExplore.description}</p>
      </main> : key === 'profile-guides' ? <main id="main-content" className="mx-auto max-w-3xl px-6 py-12">
        <h1 className="text-4xl font-bold">Profile guides</h1>
        <p className="mt-4">{profileGuideIntro}</p>
        {guideProfiles.map(profile => <section key={profile.id} className="mt-6">
          <h2 className="text-xl font-bold">{profile.name} · {profile.role}</h2>
          <p>{profile.intro}</p>
          <a className="underline" href={`${profileGuidePath}?profile=${profile.id}`}>{profile.prompts[0]}</a>
        </section>)}
      </main> : <main id="main-content" className="mx-auto max-w-3xl px-6 py-12 sm:py-20">
        <a className="inline-flex min-h-11 items-center text-sm text-slate-600" href="/">Back to Yullo</a>
        <YulloInfoContent page={key}>
          {key === 'contact' && <a className="mt-8 inline-block underline" href="mailto:hello@yullo.co">hello@yullo.co</a>}
          {(key === 'about' || key === 'manifesto' || 'example' in yulloPublicPages[key]) &&
            <a className="mt-8 inline-block rounded-xl bg-[var(--accent)] px-5 py-3 font-bold" href="/yullo/auth?intent=claim">Create your Space</a>}
        </YulloInfoContent>
      </main>}
      <footer className="mx-auto flex max-w-3xl flex-wrap gap-5 px-6 py-8 text-sm">
        {publicPages.map(({ key, path }) => key !== 'home' && key !== 'explore' &&
          <a key={key} href={path}>{key === 'profile-guides' ? 'Profile guides' : yulloPublicPages[key].label}</a>)}
      </footer>
    </div>
  </div>
}

export function renderYulloPage(template: string, page: PublicPage, assets: string[] = []) {
  const head = /<!--yullo:meta-->[\s\S]*?<!--\/yullo:meta-->/
  const root = '<div id="root"></div>'
  if (!head.test(template) || !template.includes(root)) throw new Error('Yullo HTML template is missing its metadata or root')
  return template
    .replace(head, () => renderToStaticMarkup(pageHead(page, assets)))
    .replace(root, () => renderToStaticMarkup(pageBody(page)))
}
