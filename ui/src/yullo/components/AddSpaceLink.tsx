import { useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { DEFAULT_SOURCE_USE, yulloOnboardingApi } from '../api/onboarding';
import { SourceLinkField, hasLinkTarget } from '../forms/core/SourceLinkField';
import { SourceUseFields } from '../forms/core/SourceUseFields';

export function AddSpaceLink({ spaceId }: { spaceId: string }) {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState('');
  const [use, setUse] = useState(DEFAULT_SOURCE_USE);
  const client = useQueryClient();
  const add = useMutation({
    mutationFn: () => yulloOnboardingApi.addSourceUrl(url.trim(), 'url', spaceId, undefined, true, use),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['space-sources', spaceId] });
      setOpen(false);
    },
  });

  return (
    <Dialog.Root open={open} onOpenChange={next => {
      if (add.isPending) return;
      if (next) {
        setUrl('');
        setUse(DEFAULT_SOURCE_USE);
        add.reset();
      }
      setOpen(next);
    }}>
      <Dialog.Trigger aria-label="Add a link" title="Add a link"
        className="grid h-10 w-10 cursor-pointer place-items-center rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] text-[var(--text-primary)] hover:bg-[var(--accent-soft)]">
        <Plus size={18} />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[100] bg-black/60" />
        <Dialog.Content aria-describedby={undefined} className="yullo-app fixed left-1/2 top-1/2 z-[110] max-h-[90dvh] w-[calc(100%-32px)] max-w-md -translate-x-1/2 -translate-y-1/2 space-y-4 overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 text-[var(--text-primary)] shadow-2xl sm:p-6">
          <Dialog.Title className="text-lg font-semibold">Add a link</Dialog.Title>
          <form className="space-y-4" onSubmit={event => {
            event.preventDefault();
            if (!add.isPending && hasLinkTarget(url)) add.mutate();
          }}>
            <SourceLinkField value={url} onChange={setUrl} disabled={add.isPending} />
            <SourceUseFields value={use} onChange={setUse} disabled={add.isPending} />
            {add.isError && <p role="alert" className="text-sm">Couldn’t add that link. Check the address and try again.</p>}
            <div className="flex justify-end gap-3 text-sm">
              <Dialog.Close type="button" disabled={add.isPending} className="px-4 text-[var(--text-secondary)]">Cancel</Dialog.Close>
              <button type="submit" disabled={add.isPending || !hasLinkTarget(url)}
                className="min-h-11 rounded-xl border border-black bg-[var(--accent-solid)] px-5 font-medium text-[var(--accent-on-solid)] disabled:opacity-50">
                {add.isPending ? 'Adding…' : 'Add link'}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
