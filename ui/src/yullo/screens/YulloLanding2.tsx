import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, Instagram, Menu, Plus, ShoppingBag, X } from 'lucide-react'
import { faGithub, faInstagram, faLinkedin, faSpotify, faTiktok, faYoutube } from '@fortawesome/free-brands-svg-icons'
import { YulloAuraInteractive } from '../components/YulloAuraInteractive'
import { YulloClaimHandle } from '../components/YulloClaimHandle'
import { YulloLogo, YulloMark, YulloWordmark } from '../components/YulloLogo'
import { yulloLandingPath } from '../config'
import { guideLinks, yulloHome } from '../config/publicPages'
import nia from '../assets/landing/nia.webp'
import jacket from '../assets/landing/jacket.webp'
import '../styles/public.css'
import '../styles/landing2.css'

const signup = '/yullo/auth?intent=claim'
const reel = 'https://www.instagram.com/yulloco/reel/DhlbNbcpiqi/'
const platforms = [
  ['Instagram', faInstagram], ['TikTok', faTiktok], ['YouTube', faYoutube],
  ['Spotify', faSpotify], ['LinkedIn', faLinkedin], ['GitHub', faGithub],
] as const

function Navigation() {
  const [open, setOpen] = useState(false)
  const toggle = useRef<HTMLButtonElement>(null)
  return (
    <header className="y2-header" onKeyDown={event => {
      if (open && event.key === 'Escape') {
        setOpen(false)
        toggle.current?.focus()
      }
    }} onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
    }}>
      <a href="#top" aria-label="Yullo home" onClick={() => setOpen(false)}><YulloLogo className="h-10" /></a>
      <button type="button" ref={toggle} className="y2-menu" aria-expanded={open} aria-controls="y2-nav"
        aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>
        {open ? <X /> : <Menu />}
      </button>
      <nav id="y2-nav" aria-label="Main navigation" data-open={open} onClick={() => setOpen(false)}>
        <a href="#how-it-works">How it works</a>
        <a href="#aura">Ask Aura</a>
        <Link to="/yullo/explore">Explore</Link>
        <a href="#guides">Guides</a>
        <a href="#faq">FAQs</a>
      </nav>
      <div className="flex items-center gap-2">
        <Link to="/yullo/auth" className="y2-login">Log in</Link>
        <Link to={signup} className="y2-button">Start free <ArrowUpRight size={18} aria-hidden="true" /></Link>
      </div>
    </header>
  )
}

function CreatorExample() {
  const details = useRef<HTMLDialogElement>(null)
  return (
    <figure className="y2-scene" aria-label="Example of a creator’s Yullo links">
      <svg className="y2-loop" viewBox="0 0 160 130" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" aria-hidden="true">
        <path d="M4 8c-3 52 90 100 105 52 11-36-64-22-50 23 8 26 47 39 89 25m-24-13 29 11-19 20" />
      </svg>
      <svg className="y2-rays" viewBox="0 0 98 95" fill="currentColor" aria-hidden="true">
        <path d="M3 57C5 37 8 8 14 3c4-4 12-2 11 4-1 9-12 39-17 51-1 3-6 2-5-1ZM24 66C31 50 63 14 71 16c7 1 8 10 2 13L29 69c-3 3-6 1-5-3ZM39 82c18-9 48-19 54-15 6 4 3 13-3 13l-50 7c-4 1-5-3-1-5Z" />
      </svg>
      <div className="y2-phone">
        <img src={nia} alt="Nia wearing a cherry red jacket with cream racing stripes" width="941" height="1672" />
        <div className="y2-profile">
          <strong>Nia Kapoor</strong>
          <p><span className="max-[360px]:hidden">Street style · </span>Example profile</p>
          <button type="button" onClick={() => details.current?.showModal()}>
            <ShoppingBag aria-hidden="true" /> Shop my look <ArrowUpRight aria-hidden="true" />
          </button>
          <a href={reel} target="_blank" rel="noreferrer">
            <Instagram aria-hidden="true" /> Watch the reel <ArrowUpRight aria-hidden="true" />
          </a>
          <a href="#aura"><YulloMark className="size-6" alt="" /> Ask Aura <ArrowRight aria-hidden="true" /></a>
        </div>
      </div>
      <div className="y2-question">Where’s that<br /> jacket from?</div>
      <button type="button" className="y2-item" aria-label="View example answer about the Cherry Racer Jacket"
        onClick={() => details.current?.showModal()}>
        <img src={jacket} alt="" width="660" height="660" />
        <span>Cherry Racer<br />Jacket <ArrowUpRight aria-hidden="true" /></span>
      </button>
      <dialog className="y2-dialog" aria-labelledby="y2-item-title" ref={details}>
        <button type="button" aria-label="Close" onClick={() => details.current?.close()}><X /></button>
        <img src={jacket} alt="Red leather jacket with cream stripes" width="660" height="660" />
        <div className="p-6">
          <p className="mb-2 flex items-center gap-2 font-bold"><YulloMark alt="" className="size-7" /> Example answer from Aura</p>
          <h2 id="y2-item-title" className="text-3xl font-black tracking-tight">Cherry Racer Jacket</h2>
          <p className="my-3">It’s the Cherry Racer Jacket from Rue Nine. Nia linked it under “Shop my look.”</p>
          <p className="mb-5 text-sm">Nia and the shop are fictional. In a live profile, the creator can link to the actual store.</p>
          <a className="y2-button" href={reel} target="_blank" rel="noreferrer">Watch the reel <ArrowUpRight aria-hidden="true" /></a>
        </div>
      </dialog>
    </figure>
  )
}

function LinkStrip() {
  return (
    <div className="y2-strip">
      <div className="y2-width">
        <Link to="/yullo/features/custom-spaces">Bring your links <ArrowRight size={20} aria-hidden="true" /></Link>
        <ul aria-label="Examples of sites you can link to">
          {platforms.map(([name, { icon }]) => (
            <li key={name}>
              <svg aria-hidden="true" fill="currentColor" viewBox={`0 0 ${icon[0]} ${icon[1]}`}><path d={String(icon[4])} /></svg>
              {name}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

const questions = [
  ['Is Yullo free?', 'Yes. You can create a profile, choose a link and share it for free.'],
  ['Do people need an account to ask a question?', 'No. Anyone with your published link can visit your profile and ask as a guest.'],
  ['What does Aura use to answer?', 'Aura is Yullo’s AI assistant. It uses the information you choose for your profile. You can try questions yourself before publishing and update the details later.'],
  ['Can I keep my existing links?', 'Yes. Add your social accounts, portfolio, store or booking page. Visitors can open those links directly or ask Aura about what you share.'],
  ['Will my profile appear in Explore?', 'You decide. Publish to share your link, then turn on Discoverable if you also want people to find your profile in Explore.'],
]

function Footer() {
  return (
    <footer className="y2-footer">
      <div className="y2-width">
        <Link to={yulloLandingPath()} className="y2-wordmark" aria-label="Yullo home"><YulloWordmark className="block h-16" decorative /></Link>
        <nav aria-label="Product">
          <h3>Product</h3>
          <a href="#how-it-works">How it works</a>
          <a href="#aura">Ask Aura</a>
          <Link to="/yullo/explore">Explore profiles</Link>
          <Link to="/yullo/auth">Log in</Link>
          <Link to={signup}>Start free</Link>
        </nav>
        <nav aria-label="Guides">
          <h3>Guides</h3>
          {guideLinks.map(guide => <Link key={guide.key} to={guide.path}>{guide.label}</Link>)}
        </nav>
        <nav aria-label="Company">
          <h3>Company</h3>
          <Link to="/yullo/about">About</Link>
          <Link to="/yullo/manifesto">Manifesto</Link>
          <Link to="/yullo/contact">Contact</Link>
          <a href="#faq">FAQs</a>
          <a href="https://www.instagram.com/yulloco/" target="_blank" rel="noreferrer">Instagram ↗</a>
          <a href="https://www.linkedin.com/company/yullo-co/" target="_blank" rel="noreferrer">LinkedIn ↗</a>
        </nav>
        <nav aria-label="Legal">
          <h3>Legal</h3>
          <Link to="/yullo/privacy">Privacy Policy</Link>
          <Link to="/yullo/terms">Terms of Service</Link>
        </nav>
        <div className="y2-copyright">© {new Date().getFullYear()} Yullo <a href="mailto:hello@yullo.co">hello@yullo.co</a></div>
      </div>
    </footer>
  )
}

export default function YulloLanding2() {
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [hash])

  return (
    <div id="top" className="yullo-marketing y2">
      <a href="#main-content" className="sr-only focus:not-sr-only">Skip to content</a>
      <Navigation />
      <main id="main-content" tabIndex={-1}>
        <section className="y2-width y2-hero">
          <div className="y2-pitch">
            <h1>Your links.<br />Now with<br /><span>answers.
              <svg aria-hidden="true" viewBox="0 0 432 25" fill="currentColor">
                <path d="M2 18C81 2 293-8 415 9c19 3 22 15-1 13C267 8 135 12 7 25c-8 1-9-5-5-7Z" />
              </svg>
            </span></h1>
            <p>One link in bio for your work, socials and favorite finds. Visitors ask a question and Yullo’s AI finds the right link.</p>
            <YulloClaimHandle inline />
          </div>
          <CreatorExample />
        </section>
        <LinkStrip />
        <section id="how-it-works" className="y2-width y2-how">
          <div>
            <h2 className="y2-heading">How it works</h2>
            <ol>
              {yulloHome.steps.map(([title, body], index) => <li key={title}>
                <span>0{index + 1}</span><div><h3>{title}</h3><p>{body}</p></div>
              </li>)}
            </ol>
            <Link to="/yullo/explore" className="y2-link">Explore profiles <ArrowUpRight aria-hidden="true" /></Link>
          </div>
          <YulloAuraInteractive />
        </section>
        <section id="guides" className="y2-guides">
          <div className="y2-width y2-split">
            <h2 className="y2-heading">Yullo guides</h2>
            <div>{guideLinks.map(guide => <Link key={guide.key} to={guide.path}>
              {guide.label} <ArrowUpRight aria-hidden="true" />
            </Link>)}</div>
          </div>
        </section>
        <section id="faq" className="y2-width y2-split">
          <div>
            <h2 className="y2-heading">FAQs</h2>
            <Link to="/yullo/contact" className="y2-link">Ask us a question <ArrowUpRight aria-hidden="true" /></Link>
          </div>
          <div>
            {questions.map(([question, answer]) => <details key={question}>
              <summary>{question} <Plus aria-hidden="true" /></summary>
              <p>{answer}</p>
            </details>)}
          </div>
        </section>
        <section className="y2-end">
          <h2 className="y2-heading">Every connection starts with a Yullo.</h2>
          <a className="y2-button" href="#claim">Choose your link <ArrowRight size={20} aria-hidden="true" /></a>
        </section>
      </main>
      <Footer />
    </div>
  )
}
