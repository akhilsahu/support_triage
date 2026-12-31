import { useState } from 'react'
import { profiles, topics, type Example } from '../config/auraExamples'
import { AuraQuestion } from './AuraQuestion'

export function YulloAuraInteractive() {
  const [selectedId, select] = useState(profiles[0].id)
  const selected = [...profiles, ...topics].find(item => item.id === selectedId) ?? profiles[0]

  function exampleButton(example: Example) {
    return (
      <button type="button" key={example.id} aria-pressed={selected === example}
        onClick={() => select(example.id)}
        className="flex min-h-11 min-w-max flex-1 flex-col items-center justify-center gap-1 rounded-xl border border-transparent px-1 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-200 aria-pressed:border-current aria-pressed:bg-[var(--accent-soft)] aria-pressed:text-[var(--accent-ink)] sm:flex-row sm:gap-2 sm:text-sm">
        <example.icon className="h-4 w-4 shrink-0" aria-hidden="true" />{example.role}
      </button>
    )
  }

  return (
    <section id="aura" aria-labelledby="aura-title" className="min-w-0 rounded-[2rem] border border-slate-300 bg-white p-4 shadow-[0_20px_70px_-36px_rgba(16,24,40,0.32)] [--surface:white] [--border:#64748b] [--text-secondary:#475569] [--text-muted:#64748b] sm:p-7">
      <div className="flex items-center justify-between gap-3">
        <h2 id="aura-title" className="font-satoshi text-lg font-bold">Ask Aura</h2>
        <span className="text-xs text-slate-600">{selected.source ? 'Independent guide' : 'Fictional profile'}</span>
      </div>
      <div className="mt-4 space-y-1 rounded-2xl bg-slate-100 p-1">
        <div role="group" aria-label="Profiles" className="flex flex-wrap gap-1">
          {profiles.map(exampleButton)}
        </div>
        <div role="group" aria-label="Guides and topics" className="flex flex-wrap gap-1 border-t border-slate-200 pt-1 max-sm:[&_svg]:hidden max-[350px]:[&>button]:basis-2/5 lg:max-xl:[&_svg]:hidden">
          {topics.map(exampleButton)}
        </div>
      </div>
      <div className="my-6" aria-live="polite">
        <h3 className="font-satoshi text-2xl font-bold tracking-tight">{selected.name}</h3>
        <p className="mt-1 text-base text-slate-600">{selected.intro}</p>
        {selected.source && (
          <a href={selected.source.url} target="_blank" rel="noopener noreferrer"
            className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4">
            Read the source on {selected.source.label}
          </a>
        )}
      </div>
      <AuraQuestion key={selected.id} endpoint={`/public/examples/${selected.id}/ask`}
        prompts={selected.prompts} label={`Ask about ${selected.name}`} />
    </section>
  )
}
