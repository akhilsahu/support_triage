import { ArrowUpRight, CalendarDays, Layers, Newspaper, ScanEye } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { AppearanceSpaceSummary } from '../../../../api/appearance'
import { spaceTypeLabel, useSpaceHierarchy } from '../../../../api/spaces'
import type { SpacePresentationConfig } from '../../presentation/schema'
import type { PreviewTarget } from '../../preview/SubspaceSample'

interface Props {
  space: AppearanceSpaceSummary
  config: SpacePresentationConfig
  onChange: (config: SpacePresentationConfig) => void
  onPreview: (label: PreviewTarget, example?: boolean) => void
}

export function StudioSubspaces({ space, config, onChange, onPreview }: Props) {
  const hierarchy = useSpaceHierarchy(space.id)
  const children = hierarchy.data?.filter(node => node.parent_space_id === space.id && node.active && node.status !== 'archived')
  const groups = [
    {
      label: 'Upcoming events', icon: CalendarDays, count: space.upcomingEvents?.length,
      info: 'The next 3 scheduled events.',
      enabled: config.sections.some(s => s.type === 'upcoming_events' && s.visible),
      change: (visible: boolean) => onChange({ ...config, sections: config.sections.map(s =>
        s.type === 'upcoming_events' ? { ...s, visible } : s) }),
    },
    {
      label: 'Recent posts', icon: Newspaper, count: space.recentPosts?.length,
      info: 'Your latest 10 posts and announcements.',
      enabled: !!config.dynamicPosts,
      change: (dynamicPosts: boolean) => onChange({ ...config, dynamicPosts }),
    },
    {
      label: 'More to explore', icon: Layers, count: space.subspaceCards?.length,
      info: 'Up to 12 services, projects, jobs and other pages.',
      enabled: !!config.showSubspaces,
      change: (showSubspaces: boolean) => onChange({ ...config, showSubspaces }),
    },
  ] as const

  return (
    <section className="studio-subspaces" aria-label="Subspace settings">
      {!space.isSubspace && <>
        <p>Sections update automatically. Only live pages appear, and empty sections stay hidden.</p>
        {groups.map(({ label, icon: Icon, count, info, enabled, change }) => (
          <div key={label} className="studio-feed">
            <label>
              <span className="studio-feed-icon"><Icon size={19} aria-hidden="true" /></span>
              <span><strong>{label}</strong><small>{info}</small></span>
              <input type="checkbox" role="switch" aria-label={label} checked={enabled}
                onChange={event => change(event.target.checked)} />
            </label>
            {!count ? (
              <button type="button" className="studio-jump" onClick={() => onPreview(label, true)}
                aria-label={`See example of ${label}`}><ScanEye size={15} /> See example</button>
            ) : !enabled ? (
              <p className="studio-available">{count} available to show</p>
            ) : (
              <button type="button" className="studio-jump" onClick={() => onPreview(label)} aria-label={`Preview ${label}`}>
                <ScanEye size={15} /> View in preview ({count})
              </button>
            )}
          </div>
        ))}
      </>}
      <h2>Linked pages</h2>
      <p>Open a page in a new tab to edit its design.</p>
      {hierarchy.isError ? <button type="button" className="underline" onClick={() => void hierarchy.refetch()}>Reload linked pages</button>
        : !children ? <p role="status">Loading…</p>
        : children.length ? children.map(child => (
          <Link key={child.id} className="studio-child" target="_blank" rel="noopener noreferrer"
            to={`/yullo/spaces/${child.id}/appearance2`}>
            {child.logo_url ? <img alt="" src={child.logo_url} /> : <span aria-hidden="true">{Array.from(child.name)[0]}</span>}
            <span><strong>{child.name}</strong><small>{child.type_label || spaceTypeLabel(child.space_type)} · {child.status === 'live' ? 'Live' : 'Private'}</small></span>
            <ArrowUpRight size={17} aria-hidden="true" />
          </Link>
        )) : <p>No linked pages yet.</p>}
      <Link className="studio-manage" target="_blank" rel="noopener noreferrer" to={`/yullo/spaces/${space.id}#manage-subspaces`}>
        Add or manage subspaces <ArrowUpRight size={16} />
      </Link>
    </section>
  )
}
