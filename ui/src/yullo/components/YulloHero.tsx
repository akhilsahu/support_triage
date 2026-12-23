import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { yulloConfig } from '../config'
import { YulloAuraInteractive } from './YulloAuraInteractive'

export function YulloHero() {
  const { heroLead, heroEnding, heroSubtitle } = yulloConfig.nomenclature
  return (
    <section className="mx-auto grid max-w-7xl items-center gap-9 px-5 py-10 sm:px-9 sm:py-16 lg:grid-cols-2 lg:gap-16 lg:px-12 lg:py-24">
      <div>
        <h1 className="hero-title font-satoshi font-bold tracking-tight">
          <span className="bg-[linear-gradient(transparent_78%,var(--accent)_78%)]">{heroLead}</span>{' '}
          <span className="block">{heroEnding}.</span>
        </h1>
        <p className="mt-5 max-w-lg text-base leading-relaxed text-slate-700 sm:text-lg sm:leading-relaxed">
          {heroSubtitle}
        </p>
        <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1">
          <Link to="/yullo/auth?intent=claim" className="yullo-cta inline-flex min-h-12 items-center gap-2 rounded-xl px-3 text-sm font-bold sm:px-5 sm:text-base">
            Create my free profile <ArrowRight className="h-5 w-5" aria-hidden="true" />
          </Link>
          <a className="inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4" href="#claim">Choose my link</a>
        </div>
      </div>
      <YulloAuraInteractive />
    </section>
  )
}
