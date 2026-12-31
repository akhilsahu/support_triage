import { Link } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Mail } from 'lucide-react'
import { YulloPublicLayout } from '../components/YulloPublicLayout'
import { YulloInfoContent } from '../components/YulloInfoContent'
import { yulloLandingPath } from '../config'
import { yulloPublicPages, type YulloPublicPage } from '../config/publicPages'

export function YulloInfo({ page }: { page: YulloPublicPage }) {
  const canCreate = page === 'about' || page === 'manifesto' || 'example' in yulloPublicPages[page]
  return (
    <YulloPublicLayout>
      <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-3xl px-6 py-12 sm:py-20">
        <Link to={yulloLandingPath()} className="inline-flex min-h-11 items-center gap-2 text-sm text-slate-600 hover:text-slate-900"><ArrowLeft className="h-4 w-4" />Back to Yullo</Link>
        <YulloInfoContent page={page}>
          {page === 'contact' ? <a href="mailto:hello@yullo.co" className="mt-10 inline-flex min-h-12 items-center gap-3 rounded-xl bg-[var(--accent)] px-6 py-3 font-semibold"><Mail className="h-5 w-5" />hello@yullo.co</a>
            : canCreate ? <Link to="/yullo/auth?intent=claim" className="mt-10 inline-flex min-h-12 items-center gap-3 rounded-xl bg-[var(--accent)] px-6 py-3 font-semibold">Create your Space<ArrowRight className="h-4 w-4" /></Link> : null}
        </YulloInfoContent>
      </main>
    </YulloPublicLayout>
  )
}
