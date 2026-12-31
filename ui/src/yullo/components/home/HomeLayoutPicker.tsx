import { useState } from 'react';
import { Check } from 'lucide-react';
import { useHomeLayout, type HomeLayout } from '../../hooks/useHomeLayout';
import world from '../../assets/home/world.svg';

const layouts = [
  { id: 'home', label: 'Home', description: 'Network first' },
  { id: 'home_playful', label: 'Home Playful', description: 'Space cards first' },
] as const;

function LayoutPreview({ layout }: { layout: HomeLayout }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 256 112" className="w-full rounded-lg bg-[var(--canvas)]">
      {layout === 'home' ? <>
        <g fill="none" stroke="var(--text-muted)" strokeWidth="1.4">
          <path d="M47 40 128 56 85 89M109 19 128 56 181 25M202 73 128 56"/>
        </g>
        <circle cx="47" cy="40" r="11" fill="#38bdf8"/>
        <circle cx="85" cy="89" r="10" fill="#10b981"/>
        <circle cx="109" cy="19" r="8" fill="#fb923c"/>
        <circle cx="181" cy="25" r="10" fill="#a78bfa"/>
        <circle cx="202" cy="73" r="12" fill="#f472b6"/>
        <circle cx="128" cy="56" r="20" fill="var(--surface)" stroke="var(--border)" strokeWidth="2"/>
        <g fill="var(--text-primary)">
          <circle cx="128" cy="51" r="5"/>
          <path d="M118 66a10 8 0 0 1 20 0Z"/>
        </g>
      </> : <>
        <rect x="12" y="10" width="232" height="46" rx="9" fill="var(--accent)" stroke="black"/>
        <path d="M27 26h78m-78 14h30" stroke="var(--accent-on-solid)" strokeWidth="7" strokeLinecap="round"/>
        <image href={world} x="155" y="12" width="80" height="42"/>
        <rect x="166" y="65" width="78" height="37" rx="7" fill="#c0baff"/>
        <path d="M177 77h38m-38 12h53" stroke="#101014" strokeWidth="4" strokeLinecap="round"/>
        {['#65cee4', '#fb923c'].map((color, index) => (
          <g key={color} transform={`translate(12 ${65 + index * 21})`}>
            <rect width="145" height="16" rx="5" fill="var(--surface)" stroke="var(--border)"/>
            <circle cx="11" cy="8" r="5" fill={color}/>
            <path d="M24 8h58" stroke="var(--text-secondary)" strokeWidth="4" strokeLinecap="round"/>
          </g>
        ))}
      </>}
    </svg>
  );
}

export function HomeLayoutPicker({ disabled }: { disabled: boolean }) {
  const { layout, saveLayout } = useHomeLayout();
  const [failed, setFailed] = useState(false);
  return (
    <section aria-labelledby="layout-heading" className="mt-8 border-t border-[var(--border)] pt-6">
      <h2 id="layout-heading" className="text-lg font-semibold">Theme layout</h2>
      <p id="layout-help" className="mt-1 text-sm text-[var(--text-secondary)]">
        Choose how Home opens for your account in this browser.
      </p>
      <fieldset aria-labelledby="layout-heading" aria-describedby="layout-help" disabled={disabled}
        className="mt-4 grid grid-cols-2 gap-3 disabled:opacity-60 sm:gap-4">
        {layouts.map(option => {
          const selected = layout === option.id;
          return (
            <label key={option.id} className="min-w-0 cursor-pointer">
              <input type="radio" name="home-layout" value={option.id} checked={selected}
                className="peer sr-only" onChange={() => setFailed(!saveLayout(option.id))} />
              <span className={`block h-full rounded-2xl border-2 p-2 transition-colors peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--accent-ink)] sm:p-3 ${selected
                ? 'border-[var(--accent)] bg-[var(--accent-soft)]'
                : 'border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-hover)]'}`}>
                <LayoutPreview layout={option.id} />
                <span className="mt-2 flex items-center justify-between gap-1 text-sm font-semibold sm:mt-3 sm:text-base">
                  {option.label}
                  <span aria-hidden="true" className={`grid size-5 shrink-0 place-items-center rounded-full border ${selected
                    ? 'border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-on-solid)]' : 'border-[var(--text-secondary)]'}`}>
                    {selected && <Check size={14} strokeWidth={3} />}
                  </span>
                </span>
                <span className="mt-0.5 block text-xs text-[var(--text-secondary)] sm:text-sm">{option.description}</span>
              </span>
            </label>
          );
        })}
      </fieldset>
      {failed && <p role="alert" className="mt-3 text-sm">Couldn’t save your layout. Allow site storage and try again.</p>}
    </section>
  );
}
