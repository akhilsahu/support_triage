import { useState } from 'react'
import { Camera, Coins, Disc3, GraduationCap, Mountain, PenTool, Search, type LucideIcon } from 'lucide-react'
import { AuraQuestion } from './AuraQuestion'

type Example = {
  id: string
  name: string
  role: string
  icon: LucideIcon
  intro: string
  prompts: string[]
  source?: { label: string; url: string }
}

const profiles: Example[] = [
  { id: 'studio', name: 'Northstar Studio', role: 'Photographer', icon: Camera,
    intro: 'Outdoor portraits and team photos in London.',
    prompts: ['What does a shoot for four cost?', 'When will we get our photos?'] },
  { id: 'student', name: 'Mira Chen', role: 'Student', icon: GraduationCap,
    intro: 'Mira worked with two classmates on a campus navigation app.',
    prompts: ['Which part did Mira build?', 'What tools did she use?'] },
  { id: 'designer', name: 'Alex Rivera', role: 'Designer', icon: PenTool,
    intro: 'Alex redesigned how readers renew books in a library app.',
    prompts: ['How did Alex test the design?', 'What’s in a usability review?'] },
]

const topics: Example[] = [
  { id: 'search-guide', name: 'Google Search tips', role: 'Search tips', icon: Search,
    intro: 'An independent guide by Yullo. Google has no affiliation with this demo.',
    source: { label: 'Google Search Help', url: 'https://support.google.com/websearch/answer/2466433?hl=en' },
    prompts: ['How do I search one website?', 'How do I exclude a word?'] },
  { id: 'scrooge-mcduck', name: 'Uncle Scrooge McDuck', role: 'Scrooge', icon: Coins,
    intro: 'Meet the Scottish duck behind Duckburg’s Money Bin, from his first comic to DuckTales.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Scrooge_McDuck' },
    prompts: ['How is Scrooge related to Donald Duck?', 'Where did Scrooge first appear?'] },
  { id: 'mount-everest', name: 'Mount Everest', role: 'Everest', icon: Mountain,
    intro: 'Two countries share the summit. A question about who reached it first still lingers.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Mount_Everest' },
    prompts: ['Why is the 1924 climb a mystery?', 'How high is the summit?'] },
  { id: 'voyager-golden-record', name: 'Voyager Golden Record', role: 'Voyager', icon: Disc3,
    intro: 'In 1977, two spacecraft left Earth with a musical introduction to our planet.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Voyager_Golden_Record' },
    prompts: ['Why send whale songs into space?', 'Who chose what went on the record?'] },
]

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
