import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowUpRight, Instagram, MapPin, Utensils, X } from 'lucide-react'
import { YulloLogo, YulloMark } from '../components/YulloLogo'
import { AuraQuestion } from '../components/AuraQuestion'
import { profiles, topics, type Example } from '../config/auraExamples'
import { yulloLandingPath } from '../config'
import { guideLinks } from '../config/publicPages'
import jacket from '../assets/landing/jacket.webp'
import cove from '../assets/landing/cove.webp'
import '../styles/public.css'
import '../styles/landing2.css'
import '../styles/profile-guides.css'

const reel = 'https://www.instagram.com/yulloco/reel/DhlbNbcpiqi/'
const people: Example[] = [
  { id: 'creator', name: 'Nia Kapoor', role: 'Creator', icon: Instagram,
    intro: 'Nia shares street style reels and links to the pieces she wears.',
    prompts: ['Where’s that jacket from?', 'How did Nia style it?'] },
  { id: 'restaurant', name: 'Olive Terrace', role: 'Restaurant', icon: Utensils,
    intro: 'Rooftop and indoor dining in Lucknow.',
    prompts: ['What’s on the menu?', 'Can we sit on the rooftop?'] },
  ...profiles,
  { id: 'traveller', name: 'Kai', role: 'Traveller', icon: MapPin,
    intro: 'Kai shares the places and photographs from his three days on Milos.',
    prompts: ['Where’s that rocky beach?', 'What was Kai’s itinerary?'] },
]

function Outfit() {
  const details = useRef<HTMLDialogElement>(null)
  return <>
    <button className="yg-feature" type="button" onClick={() => details.current?.showModal()}>
      <img src={jacket} alt="" width="64" height="64" />
      <span>Shop my look<strong>Cherry Racer Jacket</strong></span>
      <ArrowUpRight aria-hidden="true" />
    </button>
    <dialog className="yg-dialog" aria-labelledby="yg-jacket" ref={details}>
      <button type="button" aria-label="Close" onClick={() => details.current?.close()}><X /></button>
      <img src={jacket} alt="Red leather jacket with cream racing stripes" width="660" height="660" />
      <div className="p-6">
        <h2 id="yg-jacket" className="text-3xl font-black tracking-tight">Cherry Racer Jacket</h2>
        <p className="my-4">Nia paired this Rue Nine jacket with a white tee and loose blue jeans.</p>
        <a className="y2-button" href={reel} target="_blank" rel="noreferrer">Watch the reel <ArrowUpRight aria-hidden="true" /></a>
      </div>
    </dialog>
  </>
}

function GuidePortrait({ profile }: { profile: Example }) {
  return <div className="yg-photo" data-profile={profile.id}>
    {profile.source && <profile.icon aria-hidden="true" />}
    <div>
      <p>{profile.role}</p>
      <strong>{profile.name}</strong>
    </div>
  </div>
}

function GuideActions({ profile }: { profile: Example }) {
  if (profile.id === 'creator') return <>
    <Outfit />
    <a className="yg-external" href={reel} target="_blank" rel="noreferrer">
      <Instagram size={18} aria-hidden="true" /> Watch the reel <ArrowUpRight size={16} aria-hidden="true" />
    </a>
  </>
  if (profile.id === 'traveller') return (
    <a className="yg-feature" href="https://www.google.com/maps/search/?api=1&query=Sarakiniko+Beach+Milos+Greece" target="_blank" rel="noreferrer">
      <img src={cove} alt="" width="64" height="64" />
      <span>View map<strong>Sarakiniko Beach</strong></span>
      <ArrowUpRight aria-hidden="true" />
    </a>
  )
  if (profile.source) return <a className="yg-external" href={profile.source.url} target="_blank" rel="noreferrer">
    Read the source on {profile.source.label} <ArrowUpRight size={16} aria-hidden="true" />
  </a>
  return null
}

export default function YulloProfileGuides() {
  const [params, setParams] = useSearchParams()
  const panel = useRef<HTMLElement>(null)
  const selected = [...people, ...topics].find(item => item.id === params.get('profile')) ?? people[0]
  useEffect(() => { window.scrollTo(0, 0) }, [])

  function choice(item: Example) {
    return <button key={item.id} type="button" aria-pressed={item === selected} aria-controls="guide-answer"
      onClick={() => {
        setParams({ profile: item.id }, { replace: true, preventScrollReset: true })
        if (item.source) panel.current?.scrollIntoView({ block: 'start' })
      }}>
      {item.source ? <item.icon size={18} aria-hidden="true" /> : <span data-profile={item.id} />}
      {item.role}
    </button>
  }

  return (
    <div className="yullo-marketing y2 yg">
      <a href="#main-content" className="sr-only focus:not-sr-only">Skip to content</a>
      <header className="yg-nav">
        <Link to={yulloLandingPath()} aria-label="Yullo home"><YulloLogo className="h-8 sm:h-10" /></Link>
        <Link to={yulloLandingPath()} className="hidden items-center gap-2 font-bold sm:flex"><ArrowLeft size={17} aria-hidden="true" /> Back to Yullo</Link>
        <Link to="/yullo/auth?intent=claim" className="y2-button">Start free <ArrowUpRight size={17} aria-hidden="true" /></Link>
      </header>
      <main id="main-content" tabIndex={-1} className="yg-content">
        <h1 className="y2-heading">Profile guides</h1>
        <p>Pick a profile and ask Aura a question. No sign-in needed.</p>
        <div role="group" aria-label="Choose a profile" className="yg-options">{people.map(choice)}</div>
        <section id="guide-answer" className="yg-panel" aria-labelledby="yg-title" ref={panel}>
          <GuidePortrait profile={selected} />
          <div className="y2-aura">
            <div aria-live="polite">
              <div className="flex items-center gap-2 font-bold">
                <YulloMark className="size-7" alt="" /> Ask Aura
                {selected.source && <span className="ml-auto text-xs font-medium text-neutral-600">Independent guide</span>}
              </div>
              <h2 id="yg-title">{selected.name}</h2>
              <p>{selected.intro}</p>
            </div>
            {selected.id === 'restaurant' && (
              <section className="yg-menu" aria-labelledby="yg-menu-title">
                <h3 id="yg-menu-title"><Utensils size={16} aria-hidden="true" /> Dinner menu highlights</h3>
                <ul>
                  <li>Paneer tikka</li>
                  <li>Mushroom flatbread</li>
                </ul>
                <p>Both vegetarian · Tue–Sun, 6–10 pm</p>
              </section>
            )}
            {/* Remount on selection to abort outstanding requests and clear the previous answer. */}
            <AuraQuestion key={selected.id} endpoint={`/public/examples/${selected.id}/ask`}
              prompts={selected.prompts} label={`Ask about ${selected.name}`} />
            <GuideActions profile={selected} />
          </div>
        </section>
        <div className="yg-options yg-topics" role="group" aria-label="Independent guides">
          <strong>More topics</strong>{topics.map(choice)}
        </div>
        <nav className="yg-more" aria-label="Setup guides">
          {guideLinks.map(guide => <Link key={guide.key} to={guide.path}>{guide.label}<ArrowUpRight size={16} aria-hidden="true" /></Link>)}
        </nav>
      </main>
    </div>
  )
}
