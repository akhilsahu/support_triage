import { useId } from 'react';
import type { SourceUseOptions } from '../../api/onboarding';

export function SourceUseFields({ value, onChange, disabled = false }: {
  value: SourceUseOptions;
  onChange: (value: SourceUseOptions) => void;
  disabled?: boolean;
}) {
  const id = useId();
  return <fieldset disabled={disabled} className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
    <legend className="px-1 text-sm font-medium text-[var(--text-primary)]">How to use this source</legend>
    <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm text-[var(--text-primary)]">
      <input type="checkbox" checked={value.ingest} onChange={event => onChange({ ...value, ingest: event.target.checked })} aria-describedby={`${id}-knowledge`} className="mt-1 h-4 w-4 shrink-0 accent-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]" />
      <span>Use as knowledge<span id={`${id}-knowledge`} className="mt-1 block text-xs leading-relaxed text-[var(--text-secondary)]">Aura checks facts in the background. You can reject them later. Uncheck to store the source without using it.</span></span>
    </label>
    <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm text-[var(--text-primary)]">
      <input type="checkbox" checked={value.public_resource} onChange={event => onChange({ ...value, public_resource: event.target.checked })} aria-describedby={`${id}-resource`} className="mt-1 h-4 w-4 shrink-0 accent-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]" />
      <span>Available to visitors<span id={`${id}-resource`} className="mt-1 block text-xs leading-relaxed text-[var(--text-secondary)]">Visitors can open the original link or view and download the full file in the chatbot when this Space is live.</span></span>
    </label>
  </fieldset>;
}
