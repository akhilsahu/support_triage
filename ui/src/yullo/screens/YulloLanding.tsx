import { YulloCanvasNetwork } from '../components/YulloCanvasNetwork'
import { YulloPublicLayout } from '../components/YulloPublicLayout'
import { YulloHero } from '../components/YulloHero'
import { YulloClaimHandle } from '../components/YulloClaimHandle'

const steps = [
  ['Choose what to share', 'Add a project, a price list or a link to your work. You choose which files visitors can open.'],
  ['Preview the answers', 'Choose what Aura, your AI assistant, can use. Ask a question a client or recruiter would ask and review the answer before you publish.'],
  ['Share your link', 'Add your Yullo link to your résumé, bio or email signature. Visitors can ask questions as guests.'],
]

export function YulloLanding() {
  return (
    <YulloPublicLayout>
      <YulloCanvasNetwork />
      <main id="main-content" tabIndex={-1} className="relative z-10">
        <YulloHero />
        <section id="how-it-works" className="mx-auto max-w-7xl bg-white/80 px-5 py-12 sm:px-9 lg:px-12">
          <h2 className="font-satoshi text-3xl font-bold tracking-tight">How it works</h2>
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            {steps.map(([title, text], i) => <li key={title}>
              <h3 className="text-lg font-semibold"><span className="mr-3 font-mono text-sm text-slate-600">0{i + 1}</span>{title}</h3>
              <p className="mt-2 leading-relaxed text-slate-600">{text}</p>
            </li>)}
          </ol>
        </section>
        <YulloClaimHandle />
      </main>
    </YulloPublicLayout>
  )
}
