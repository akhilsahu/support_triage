import * as React from 'react'
import { guideLinks, yulloPublicPages, type YulloPublicPage } from '../config/publicPages'

// Shared by the public HTML build and the interactive page.
export function YulloInfoContent({ page, children }: { page: YulloPublicPage; children?: React.ReactNode }) {
  const content = yulloPublicPages[page]
  const guide = 'example' in content
  return <>
    <p className="mt-8 text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">{content.label}</p>
    <h1 className="mt-4 font-satoshi text-4xl font-bold leading-tight tracking-tight sm:text-5xl">{content.title}</h1>
    <p className="mt-6 text-lg leading-relaxed text-slate-600">{content.description}</p>
    {guide && <section className="mt-9 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
      <p className="text-xs font-semibold uppercase tracking-widest text-slate-600">Example</p>
      <h2 className="mt-2 font-satoshi text-2xl font-bold">{content.example.title}</h2>
      <dl className="mt-4 divide-y divide-slate-200">
        {content.example.rows.map(([name, value]) => <div key={name} className="grid gap-1 py-3 sm:grid-cols-[11rem_1fr] sm:gap-5">
          <dt className="font-semibold">{name}</dt>
          <dd className="leading-relaxed text-slate-700">{value}</dd>
        </div>)}
      </dl>
    </section>}
    <div className="mt-12 space-y-10 border-t border-slate-200 pt-10">
      {content.sections.map(section => <section key={section.title}>
        <h2 className="font-satoshi text-xl font-bold">{section.title}</h2>
        <p className="mt-3 text-base leading-7 text-slate-600">{section.body}</p>
      </section>)}
    </div>
    {children}
    {(guide || page === 'about') && <nav aria-label="Yullo guides" className="mt-12 border-t border-slate-200 pt-8">
      <h2 className="font-satoshi text-xl font-bold">{guide ? 'Related guides' : 'Set up your Space'}</h2>
      <ul className="mt-3">
        {guideLinks.filter(link => link.key !== page).map(link => <li key={link.key}>
          <a className="inline-flex min-h-11 items-center py-2 underline underline-offset-4" href={link.path}>{yulloPublicPages[link.key].title}</a>
        </li>)}
      </ul>
    </nav>}
  </>
}
