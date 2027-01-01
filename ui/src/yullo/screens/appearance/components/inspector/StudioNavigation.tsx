import { Layers, Orbit, PanelsTopLeft, Palette } from 'lucide-react'

const panels = [
  { title: 'Design', icon: Palette, heading: 'Page design' },
  { title: 'Content', icon: PanelsTopLeft, heading: 'Page content' },
  { title: 'Subspaces', icon: Layers, heading: 'Subspaces' },
  { title: 'Aura', icon: Orbit, heading: 'Your Aura' },
] as const
export type StudioPanel = typeof panels[number]['title']

export function StudioNavigation({ value, onChange }: { value: StudioPanel; onChange: (panel: StudioPanel) => void }) {
  const panel = panels.find(item => item.title === value)!
  return (
    <>
      <nav className="studio-nav" aria-label="Appearance tools">
        {panels.map(({ title, icon: Icon }) => (
          <button type="button" key={title} aria-pressed={value === title} onClick={event => {
            onChange(title)
            event.currentTarget.closest('aside')?.scrollTo({ top: 0 })
          }}>
            <Icon size={19} aria-hidden="true" />{title}
          </button>
        ))}
      </nav>
      <div className="studio-banner" data-panel={value}>
        <h2>{panel.heading}</h2>
        <svg aria-hidden="true" viewBox="0 0 132 90" fill="none" stroke="var(--studio-ink)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
          <path d="m8 38 7 2M11 24l8 6M24 16l2 7m86 2 6-7m-4 15 11-3"/>
          <g transform="rotate(-15 54 50)">
            <rect x="24" y="22" width="52" height="54" rx="7" fill="var(--studio-ink)"/>
            <rect x="22" y="19" width="52" height="54" rx="7" fill="var(--studio-blue)"/>
            <circle cx="39" cy="35" r="7" fill="var(--studio-peach)"/>
            <path d="m23 60 14-10 8 5 13-16 15 22v5q0 7-7 7H30q-7 0-7-7Z" fill="var(--studio-mint)"/>
          </g>
          <g transform="rotate(10 82 44)">
            <rect x="55" y="13" width="49" height="61" rx="7" fill="var(--studio-ink)"/>
            <rect x="53" y="10" width="49" height="61" rx="7" fill="var(--studio-paper)"/>
            <circle cx="78" cy="31" r="14" fill="var(--studio-sun)"/>
            <path d="M74 26v3m8-3v3m-11 5q7 10 14 0M64 53h27M64 60h16"/>
          </g>
          <path d="m90 49 29 14-11 3 8 11-7 5-8-11-6 9Z" fill="var(--studio-paper)"/>
        </svg>
      </div>
    </>
  )
}
