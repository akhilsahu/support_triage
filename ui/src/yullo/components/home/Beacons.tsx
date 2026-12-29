import { ArrowUpRight, CalendarDays, ChevronRight, Globe2, MapPin, Radio } from 'lucide-react';
import { motion, useReducedMotion } from 'framer-motion';
import { useId } from 'react';
import { Link } from 'react-router-dom';
import type { BeaconCard } from '../../api/beacon';
import type { NearbyRequest } from '../../api/nearby';
import { YulloButton } from '../core/YulloButton';

export function Beacons({ items, scope, onScopeChange, loading, failed }: {
  items: BeaconCard[]; scope: NonNullable<NearbyRequest['beacon_scope']>;
  onScopeChange: (scope: NonNullable<NearbyRequest['beacon_scope']>) => void;
  loading: boolean; failed: boolean;
}) {
  const reducedMotion = useReducedMotion();
  const scopeId = useId();
  return <section aria-labelledby="beacons-title" className="nearby-beacons mb-8">
    <div className="nearby-beacon-head"><div><h3 id="beacons-title" className="flex items-center gap-2 text-lg font-semibold"><Radio size={20} className="text-[var(--accent-ink)]" aria-hidden="true" />Beacons</h3><p className="mt-1 text-sm text-[var(--text-secondary)]">Featured events, posts and services</p></div>
    <div className="nearby-scopes" role="group" aria-label="Beacon reach">{([
      ['all', 'All'], ['nearby', 'Nearby'], ['city', 'City'], ['country', 'Country'], ['worldwide', 'Worldwide'],
    ] as const).map(([value, label]) => <button type="button" key={value} className="nearby-scope" aria-pressed={scope === value} onClick={() => onScopeChange(value)}>
      {scope === value && <motion.span aria-hidden="true" className="nearby-scope-active" layoutId={`${scopeId}-reach`} transition={reducedMotion ? { duration: 0 } : { type: 'spring', stiffness: 380, damping: 32 }} />}
      <span className="relative inline-flex items-center gap-1.5">{value === 'worldwide' && <Globe2 size={14} aria-hidden="true" />}{label}</span>
    </button>)}</div></div>
    <div aria-live="polite" aria-busy={loading}>
      {failed && <p role="status" className="py-4 text-sm text-[var(--text-secondary)]">Beacons are unavailable right now. You can still browse nearby results below.</p>}
      {loading && !items.length ? <p role="status" className="py-4 text-sm text-[var(--text-secondary)]">Finding Beacons…</p> : !failed && !items.length ? <div className="nearby-beacon-empty">
        <div className="nearby-radar" aria-hidden="true"><span /><span /><Radio size={26} strokeWidth={1.5} /></div>
        <div className="nearby-empty-copy">
          <h4 className="font-[Satoshi] text-base font-semibold tracking-tight">{scope === 'worldwide' ? 'No active Beacons right now' : 'No Beacons in this area yet'}</h4>
          <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">{scope === 'worldwide' ? 'Check back for new events, posts and services.' : 'Explore Worldwide, or choose another area above.'}</p>
        </div>
        {scope !== 'worldwide' && <YulloButton variant="outline" size="sm" className="nearby-empty-action" onClick={() => onScopeChange('worldwide')}>Explore Worldwide<ArrowUpRight size={15} aria-hidden="true" /></YulloButton>}
      </div> : null}
      <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(min(100%,268px),1fr))]">
        {items.map(item => {
          const start = item.starts_at ? new Date(item.starts_at) : null;
          return <Link key={item.space_id} to={item.url} className="nearby-beacon-card group min-w-0 overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)] transition-colors hover:border-[var(--accent-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)] motion-reduce:transition-none">
            <div className={`relative overflow-hidden bg-[linear-gradient(135deg,var(--accent-soft),var(--surface-soft))] ${item.cover_url ? 'aspect-[16/9]' : 'flex min-h-16 items-center p-3'}`}>
              {item.cover_url
                ? <img src={item.cover_url} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-contain" />
                : <Radio size={94} strokeWidth={1} className="absolute right-2 rotate-12 opacity-[.15]" aria-hidden="true" />}
              <span className={`inline-flex max-w-full items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--text-primary)] ${item.cover_url ? 'absolute left-3 top-3' : 'relative'}`}>
                <Radio size={12} aria-hidden="true" />{item.area_label}
              </span>
            </div>
            <div className="space-y-3 p-4"><p className="text-xs font-semibold capitalize text-[var(--accent-ink)]">{item.type_label || (item.space_type === 'posting' ? 'Post' : item.space_type)}</p><h4 className="break-words text-base font-semibold leading-snug">{item.title}</h4>
              {start && !Number.isNaN(start.getTime()) && <p className="flex items-start gap-2 text-sm text-[var(--text-secondary)]"><CalendarDays size={15} className="mt-0.5 shrink-0" aria-hidden="true" /><time dateTime={item.starts_at!}>{start.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</time></p>}
              {item.location_label && <p className="flex items-start gap-2 text-sm text-[var(--text-secondary)]"><MapPin size={15} className="mt-0.5 shrink-0" aria-hidden="true" /><span className="line-clamp-2">{item.location_label}</span></p>}
              <span className="inline-flex min-h-8 items-center gap-1 text-sm font-semibold text-[var(--accent-ink)]">View page<ChevronRight size={15} aria-hidden="true" /></span>
            </div>
          </Link>;
        })}
      </div>
    </div>
  </section>;
}
