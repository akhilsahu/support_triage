import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { YulloCanvasNetwork } from '../components/YulloCanvasNetwork'
import { YulloPublicLayout } from '../components/YulloPublicLayout'
import { YulloHero, YulloHomeSteps } from '../components/YulloHero'
import { YulloClaimHandle } from '../components/YulloClaimHandle'
import { YulloAuraInteractive } from '../components/YulloAuraInteractive'

export function YulloLandingOriginal() {
  return (
    <YulloPublicLayout>
      <YulloCanvasNetwork />
      <main id="main-content" tabIndex={-1} className="relative z-10">
        <YulloHero actions={<>
          <Link to="/yullo/auth?intent=claim" className="yullo-cta inline-flex min-h-12 items-center gap-2 rounded-xl px-3 text-sm font-bold sm:px-5 sm:text-base">
            Create my free profile <ArrowRight className="h-5 w-5" aria-hidden="true" />
          </Link>
          <a className="inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4" href="#claim">Choose my link</a>
        </>}>
          <YulloAuraInteractive />
        </YulloHero>
        <YulloHomeSteps />
        <YulloClaimHandle />
      </main>
    </YulloPublicLayout>
  )
}
