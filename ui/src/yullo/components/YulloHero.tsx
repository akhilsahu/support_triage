import * as React from 'react'
import { yulloHome } from '../config/publicPages'

export function YulloHero({ actions, children }: { actions: React.ReactNode; children: React.ReactNode }) {
  const { heroLead, heroEnding, subtitle } = yulloHome
  return (
    <section className="mx-auto grid max-w-7xl items-center gap-9 px-5 py-10 sm:px-9 sm:py-16 lg:grid-cols-2 lg:gap-16 lg:px-12 lg:py-24">
      <div>
        <h1 className="hero-title font-satoshi font-bold tracking-tight">
          <span className="bg-[linear-gradient(transparent_78%,var(--accent)_78%)]">{heroLead}</span>{' '}
          <span className="block">{heroEnding}.</span>
        </h1>
        <p className="mt-5 max-w-lg text-base leading-relaxed text-slate-700 sm:text-lg sm:leading-relaxed">
          {subtitle}
        </p>
        <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1">
          {actions}
        </div>
      </div>
      {children}
    </section>
  )
}

export function YulloHomeSteps() {
  return (
    <section id="how-it-works" className="mx-auto max-w-7xl bg-white/80 px-5 py-12 sm:px-9 lg:px-12">
      <h2 className="font-satoshi text-3xl font-bold tracking-tight">How it works</h2>
      <ol className="mt-8 grid gap-8 md:grid-cols-3">
        {yulloHome.steps.map(([title, text], i) => <li key={title}>
          <h3 className="text-lg font-semibold"><span className="mr-3 font-mono text-sm text-slate-600">0{i + 1}</span>{title}</h3>
          <p className="mt-2 leading-relaxed text-slate-600">{text}</p>
        </li>)}
      </ol>
    </section>
  )
}
