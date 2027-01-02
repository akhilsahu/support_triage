import * as React from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, BookOpen, Compass, Plus } from 'lucide-react'
import { landingGuides, profileGuidePath, yulloHome } from '../config/publicPages'

type PhoneBranding = { wordmark: React.ReactNode; mark: React.ReactNode }

function YulloPhone({ branding }: { branding?: PhoneBranding }) {
  return (
    <figure className="y2-scene" aria-label="Explore Yullo">
      <svg className="y2-loop" viewBox="0 0 160 130" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" aria-hidden="true">
        <path d="M4 8c-3 52 90 100 105 52 11-36-64-22-50 23 8 26 47 39 89 25m-24-13 29 11-19 20" />
      </svg>
      <svg className="y2-rays" viewBox="0 0 98 95" fill="currentColor" aria-hidden="true">
        <path d="M3 57C5 37 8 8 14 3c4-4 12-2 11 4-1 9-12 39-17 51-1 3-6 2-5-1ZM24 66C31 50 63 14 71 16c7 1 8 10 2 13L29 69c-3 3-6 1-5-3ZM39 82c18-9 48-19 54-15 6 4 3 13-3 13l-50 7c-4 1-5-3-1-5Z" />
      </svg>
      <div className="y2-phone">
        <div className="y2-profile">
          {branding?.wordmark ?? <strong className="y2-phone-logo text-[7cqw]">Yullo</strong>}
          <Link to="/yullo/explore"><Compass aria-hidden="true" /> Explore profiles <ArrowUpRight aria-hidden="true" /></Link>
          <Link to={profileGuidePath}><BookOpen aria-hidden="true" /> Profile guides <ArrowUpRight aria-hidden="true" /></Link>
          <a href="#aura">{branding?.mark ?? <img src="/yullo/favicon.svg" alt="" className="size-5" />} Ask Aura <ArrowRight aria-hidden="true" /></a>
        </div>
      </div>
      <a className="y2-question" href="#aura">What can<br />Yullo do?</a>
    </figure>
  )
}

const questions = [
  ['What is Yullo?', 'Yullo is a social network where people can ask about what you share. Post a group project, a photo series or a trip on your profile. Someone visiting your link can ask which part you built or where you took a photo.'],
  ['Is Yullo free?', 'Yes. You can create a profile, choose a link and share it for free.'],
  ['Do people need an account to ask a question?', 'No. Anyone with your published link can visit your profile and ask as a guest.'],
  ['What does Aura use to answer?', 'Aura is Yullo’s AI assistant. It uses the information you choose for your profile. You can try questions yourself before publishing and update the details later.'],
  ['Can I keep my existing links?', 'Yes. Add your website, portfolio, store or booking page. Visitors can open those links directly or ask Aura about what you share.'],
  ['Will my profile appear in Explore?', 'You decide. Publish to share your link, then turn on Discoverable if you also want people to find your profile in Explore.'],
]

// The static page uses ordinary links until the interactive controls mount.
export function YulloLandingContent({ claim, ask, branding }: {
  claim?: React.ReactNode
  ask?: React.ReactNode
  branding?: PhoneBranding
}) {
  return (
    <main id="main-content" tabIndex={-1}>
      <section className="y2-width y2-hero">
        <div className="y2-pitch">
          <h1>A world of<br />things you<br /><span>can talk to.
            <svg aria-hidden="true" viewBox="0 0 432 25" fill="currentColor">
              <path d="M2 18C81 2 293-8 415 9c19 3 22 15-1 13C267 8 135 12 7 25c-8 1-9-5-5-7Z" />
            </svg>
          </span></h1>
          <p>Yullo is a social network where you share your stories, projects and interests. People can ask about what you share.</p>
          {claim ?? <a href="/yullo/auth?intent=claim" id="claim" className="y2-button">Claim my link <ArrowRight aria-hidden="true" /></a>}
        </div>
        <YulloPhone branding={branding} />
      </section>
      <section id="aura" className="y2-aura-band" aria-labelledby="y2-ask-title">
        <div className="y2-width y2-ask">
          <div className="y2-ask-copy">
            <h2 id="y2-ask-title" className="y2-heading">Ask <span>Aura
              <svg aria-hidden="true" viewBox="0 0 290 143" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round">
                <path d="M188 11C112 2 4 20 5 78 4 146 115 143 220 126 317 103 302 18 205 10 149 5 95 10 59 22" />
              </svg>
            </span></h2>
            <p>Aura is Yullo’s AI guide. Pick a question or type your own to see how it works.</p>
            <Link className="y2-link" to={profileGuidePath}>Try the profile guides <ArrowUpRight aria-hidden="true" /></Link>
          </div>
          <div className="y2-ask-aura">
            {ask ?? <a className="y2-button" href="#faq">Read the FAQs <ArrowRight aria-hidden="true" /></a>}
          </div>
        </div>
      </section>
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
      </section>
      <section id="guides" className="y2-guides">
        <div className="y2-width y2-split">
          <h2 className="y2-heading">Yullo guides</h2>
          <div>{landingGuides.map(guide => <Link key={guide.key} to={guide.path}>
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
      <section id="story" className="y2-end">
        <div>
          <h2 className="y2-heading">Create. Share.<br />Tell your story.</h2>
          <p>Every connection starts with a Yullo.</p>
          <a className="y2-button" href="#claim">Choose your link <ArrowRight size={20} aria-hidden="true" /></a>
        </div>
      </section>
    </main>
  )
}
