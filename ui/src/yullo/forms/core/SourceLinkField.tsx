import { useRef } from 'react';
import { Globe } from 'lucide-react';
import { ColouredIcon } from '../../components/ColouredIcon';

const suggestions = [
  ['Website', '', 'https://'],
  ['Instagram', 'instagram', 'https://instagram.com/'],
  ['YouTube', 'youtube', 'https://youtube.com/@'],
  ['X (Twitter)', 'x', 'https://x.com/'],
  ['Facebook', 'facebook', 'https://facebook.com/'],
  ['LinkedIn', 'linkedin', 'https://linkedin.com/in/'],
  ['TikTok', 'tiktok', 'https://www.tiktok.com/@'],
] as const;

export function hasLinkTarget(value: string) {
  return !!value.trim() && !suggestions.some(([, , prefix]) => value.trim() === prefix);
}

export function SourceLinkField({ value, onChange, disabled }: {
  value: string;
  onChange: (url: string) => void;
  disabled: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="space-y-3">
      <input ref={input} aria-label="Website or social link" type="url" autoFocus disabled={disabled}
        value={value} onChange={event => onChange(event.target.value)} placeholder="https://example.com"
        className="h-[52px] w-full rounded-xl border border-[var(--border)] bg-[var(--surface-soft)] px-4 text-[15px] text-[var(--text-primary)] outline-none focus:border-[var(--accent)] focus:ring-2 focus:ring-[var(--accent-soft)]" />
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Link suggestions">
        {suggestions.map(([name, icon, prefix]) => (
          <button key={name} type="button" disabled={disabled} onClick={() => {
            onChange(prefix);
            input.current?.focus();
          }} className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] px-2.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--accent-soft)] focus-visible:outline-[var(--accent)]">
            {icon ? <ColouredIcon name={icon} className="h-3.5 w-3.5" /> : <Globe size={14} />}
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}
