import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ArrowUpRight, CornerDownLeft, Menu, X } from 'lucide-react'
import { AuraQuestion } from '../components/AuraQuestion'
import { YulloClaimHandle } from '../components/YulloClaimHandle'
import { YulloLogo, YulloMark, YulloWordmark } from '../components/YulloLogo'
import { yulloLandingPath } from '../config'
import { landingGuides } from '../config/publicPages'
import { YulloLandingContent } from '../components/YulloLandingContent'
import bubble from '../assets/landing/aura-bubble.svg'
import '../styles/public.css'
import '../styles/landing2.css'

const signup = '/yullo/auth?intent=claim'
const productQuestions = ['What can I share?', 'How do I create my link?', 'Can visitors ask without signing up?']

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
      <a href="#top" aria-label="Yullo home" onClick={() => setOpen(false)}>
        <YulloLogo animated className="yullo-header-logo h-10" />
      </a>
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
          {landingGuides.map(guide => <Link key={guide.key} to={guide.path}>{guide.label}</Link>)}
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

export function YulloLanding() {
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [hash])

  return (
    <div id="top" className="yullo-marketing y2">
      <a href="#main-content" className="sr-only focus:not-sr-only">Skip to content</a>
      <Navigation />
      <YulloLandingContent
        branding={{ wordmark: <YulloWordmark className="y2-phone-logo" />, mark: <YulloMark className="size-6" alt="" /> }}
        claim={<YulloClaimHandle inline />}
        ask={<>
          <img src={bubble} width="200" height="160" alt="" />
          <AuraQuestion endpoint="/public/examples/yullo/ask" prompts={productQuestions}
            promptIcon={<CornerDownLeft size={18} aria-hidden="true" />} label="Ask about Yullo" />
        </>}
      />
      <Footer />
    </div>
  )
}
