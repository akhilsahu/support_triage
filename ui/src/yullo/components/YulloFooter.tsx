import { Link } from 'react-router-dom'
import { yulloConfig, yulloLandingPath } from '../config'
import { guideLinks } from '../config/publicPages'
import { YulloLogo } from './YulloLogo'

export function YulloFooter() {
  return (
    <footer className="bg-[#F9FBFF] border-t border-slate-200/80 pt-16 pb-12 px-6 relative z-10 text-slate-600">
      <div className="max-w-7xl mx-auto grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-10 pb-12 border-b border-slate-200/60">
        {/* Brand Col */}
        <div className="col-span-2">
          <Link to={yulloLandingPath()} aria-label="Yullo home" className="inline-flex min-h-11 items-center">
            <YulloLogo className="h-9" />
          </Link>
          <p className="mt-3 text-xs text-slate-600 max-w-sm leading-relaxed">
            {yulloConfig.nomenclature.heroTitle}
          </p>
        </div>

        {/* Product Col */}
        <div>
          <div className="text-xs font-bold text-[#101828] uppercase tracking-wider mb-4">Product</div>
          <ul className="space-y-2.5 text-xs">
            <li><Link to="/yullo/explore" className="hover:text-[#101828] transition-colors">Explore profiles</Link></li>
            <li><a href={`${yulloLandingPath()}#aura`} className="hover:text-[#101828] transition-colors">Ask Aura</a></li>
            <li><a href={`${yulloLandingPath()}#how-it-works`} className="hover:text-[#101828] transition-colors">How it works</a></li>
          </ul>
        </div>

        <div>
          <div className="text-xs font-bold text-[#101828] uppercase tracking-wider mb-4">Guides</div>
          <ul className="space-y-2.5 text-xs">
            {guideLinks.map(link => <li key={link.key}><Link to={link.path} className="hover:text-[#101828] transition-colors">{link.label}</Link></li>)}
          </ul>
        </div>

        {/* Company Col */}
        <div>
          <div className="text-xs font-bold text-[#101828] uppercase tracking-wider mb-4">Company</div>
          <ul className="space-y-2.5 text-xs">
            <li><Link to="/yullo/about" className="hover:text-[#101828] transition-colors">About</Link></li>
            <li><Link to="/yullo/manifesto" className="hover:text-[#101828] transition-colors">Manifesto</Link></li>
            <li><Link to="/yullo/contact" className="hover:text-[#101828] transition-colors">Contact</Link></li>
          </ul>
        </div>

        {/* Legal & Socials */}
        <div>
          <div className="text-xs font-bold text-[#101828] uppercase tracking-wider mb-4">Legal</div>
          <ul className="space-y-2.5 text-xs">
            <li><Link to="/yullo/privacy" className="hover:text-[#101828] transition-colors">Privacy Policy</Link></li>
            <li><Link to="/yullo/terms" className="hover:text-[#101828] transition-colors">Terms of Service</Link></li>
          </ul>
        </div>
      </div>

      {/* Bottom Copyright */}
      <div className="max-w-7xl mx-auto pt-8 flex flex-col sm:flex-row items-center justify-between text-xs text-slate-600 gap-4">
        <div>© {new Date().getFullYear()} Yullo. All rights reserved.</div>
        <div className="font-mono text-[11px]">yullo.co</div>
      </div>
    </footer>
  )
}
