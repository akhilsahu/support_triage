import { useEffect, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, Lock, Plus } from 'lucide-react';
import { isAxiosError } from 'axios';
import { useBotApi } from './api';
import { Button } from './Button';

export type Profile = {
  kind: string;
  display_name: string;
  handle: string;
  logo_url: string;
  description: string;
  purpose: string;
  category: string;
  presence: string;
  website: string;
  aura_instructions: string;
  explore_discovery: boolean;
  saved?: { title: string; status: string }[];
  revision?: number;
  parent_revision?: number;
};
type Props = {
  id: string;
  templates: Record<string, Profile>;
  handles: string[];
  cancel: () => void;
  done: (id: string) => void;
};
const box = 'rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-6';
const muted = 'text-sm text-[var(--text-secondary)]';
const field =
  'mt-1 block w-full rounded-xl border border-[var(--border-hover)] bg-[var(--surface-soft)] px-3 py-2.5 text-base';
const topics: Record<string, string> = {
  travel: 'National Park Service',
  photography: 'Wikimedia Commons',
  education: 'MIT OpenCourseWare',
  fitness: 'World Health Organization',
};

export function SpaceEditor({ id, templates, handles, cancel, done }: Props) {
  const api = useBotApi();
  const creating = id === 'new';
  const path = creating ? '/bots/space' : '/bots/' + id + '/space';
  const [profile, set] = useState<Profile>();
  const [manualHandle, setManualHandle] = useState(!creating);
  const [review, showReview] = useState(false);
  const [links, setLinks] = useState('');
  const [notes, setNotes] = useState('');
  const [file, setFile] = useState<File>();
  const [ingest, setIngest] = useState(true);
  const [share, allowDownload] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, report] = useState('');
  const loaded = useQuery({
    queryKey: ['managed', id, 'space'],
    enabled: !creating,
    gcTime: 0,
    refetchOnWindowFocus: false,
    queryFn: async () => (await api.get<Profile>(path)).data,
  });
  useEffect(() => {
    if (loaded.data) set((current) => current ?? loaded.data);
  }, [loaded.data]);
  const change = (value: Partial<Profile>) => set((p) => p && { ...p, ...value });
  const urls = links
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);
  const extra = !!(urls.length || notes.trim() || file);
  const step = !profile ? 'Choose a topic' : review ? 'Review Space' : creating ? 'Add Space' : 'Edit Space';
  useEffect(() => {
    document.getElementById('space-step')?.focus();
  }, [step]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!profile || busy) return;
    report('');
    if (!review) {
      if (!profile.display_name.trim()) return report('Enter a display name.');
      if (handles.includes(profile.handle) && profile.handle !== loaded.data?.handle)
        return report('Choose a different handle.');
      if (urls.length > 10) return report('Add up to ten links at a time.');
      if (extra && !share && !ingest) return report('Choose how to use the new sources.');
      showReview(true);
      return;
    }
    const { saved, ...details } = profile;
    const body = new FormData();
    body.append(
      'payload',
      new Blob([JSON.stringify({ ...details, links: urls, notes, ingest, public_resource: share })], {
        type: 'application/json',
      }),
      'profile.json',
    );
    if (file) body.append('file', file);
    setBusy(true);
    try {
      const result = await api.request({ method: creating ? 'post' : 'patch', url: path, data: body });
      done(result.data.id);
    } catch (e) {
      const message = isAxiosError(e) && e.response?.data?.detail;
      report(typeof message === 'string' ? message : 'Could not save. Check your details and try again.');
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold outline-none" id="space-step" tabIndex={-1}>
          {step}
        </h2>
        <Button variant="ghost" disabled={busy} onClick={cancel}>
          Cancel
        </Button>
      </div>
      {!profile ? (
        creating ? (
          <>
            <p className={muted}>
              Choose a starting point for your bot. Each topic includes a guide, photos and approved sources.
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              {Object.values(templates).map((template) => (
                <button
                  key={template.kind}
                  className={box + ' flex items-center gap-3 text-left hover:border-[var(--focus)]'}
                  onClick={() => {
                    const used = handles.includes(template.handle);
                    setManualHandle(false);
                    set({
                      ...template,
                      display_name: used ? '' : template.display_name,
                      handle: used ? '' : template.handle,
                    });
                  }}
                >
                  <img className="size-11 rounded-full" src={template.logo_url} alt="" />
                  <span className="flex-1">
                    <strong>{template.category}</strong>
                    <span className={'block ' + muted}>{topics[template.kind]}</span>
                  </span>
                  <ArrowRight size={16} />
                </button>
              ))}
            </div>
          </>
        ) : (
          <p role="status">
            {loaded.isError ? 'Could not load Space details. Reopen the editor.' : 'Loading Space…'}
          </p>
        )
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div className={box + ' space-y-4 break-words'}>
            <div className="flex items-center gap-3">
              {profile.logo_url && (
                <img
                  className="size-14 rounded-full object-cover"
                  alt=""
                  referrerPolicy="no-referrer"
                  src={profile.logo_url}
                />
              )}
              <div className="min-w-0">
                <strong>{profile.display_name || 'New Space'}</strong>
                <p className={muted}>{topics[profile.kind]}</p>
              </div>
            </div>
            {review ? (
              <div className="space-y-3">
                <p>yullo.co/{profile.handle}</p>
                <p>{profile.description}</p>
                <p className={muted}>
                  {[profile.purpose, profile.category, profile.presence, profile.website]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                <p>Explore when live · {profile.explore_discovery ? 'Listed' : 'Hidden'}</p>
                {profile.aura_instructions && (
                  <p className={muted}>Private instructions · {profile.aura_instructions}</p>
                )}
                {extra && (
                  <div className="space-y-1">
                    <strong>New knowledge</strong>
                    {urls.map((url, i) => (
                      <p key={i}>{url}</p>
                    ))}
                    <p>{file?.name}</p>
                    <p className="whitespace-pre-wrap">{notes}</p>
                    <p className={muted}>
                      {ingest ? 'Use for Aura' : 'Reference only'} ·{' '}
                      {share ? 'Visitors can access originals when live' : 'Originals private'}
                    </p>
                  </div>
                )}
                <p className={'flex items-center gap-2 ' + muted}>
                  <Lock size={15} />
                  {creating
                    ? 'Private Space · Schedule paused'
                    : 'Visibility and schedule stay unchanged. Live edits take effect on save.'}
                </p>
              </div>
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label>
                    Display name
                    <input
                      className={field}
                      required
                      maxLength={200}
                      value={profile.display_name}
                      onChange={(e) => {
                        const name = e.target.value;
                        change({
                          display_name: name,
                          ...(!manualHandle
                            ? {
                                handle: name
                                  .toLowerCase()
                                  .replace(/[^a-z0-9]+/g, '-')
                                  .slice(0, 40)
                                  .replace(/^-|-$/g, ''),
                              }
                            : {}),
                        });
                      }}
                    />
                  </label>
                  <label>
                    Handle
                    <input
                      className={field}
                      required
                      pattern="[a-z0-9][a-z0-9\-]{2,39}"
                      title="3–40 lowercase letters, digits or hyphens, starting with a letter or digit"
                      value={profile.handle}
                      onChange={(e) => {
                        setManualHandle(true);
                        change({ handle: e.target.value.toLowerCase() });
                      }}
                    />
                  </label>
                  <label>
                    Profile type
                    <select
                      className={field}
                      value={profile.purpose}
                      onChange={(e) => change({ purpose: e.target.value })}
                    >
                      <option value="person">Personal</option>
                      <option value="creator">Creator</option>
                      <option value="business">Business or brand</option>
                      <option value="organization">Community or organization</option>
                    </select>
                  </label>
                  <label>
                    Category
                    <input
                      className={field}
                      maxLength={100}
                      value={profile.category}
                      onChange={(e) => change({ category: e.target.value })}
                    />
                  </label>
                  <label>
                    Presence
                    <select
                      className={field}
                      value={profile.presence}
                      onChange={(e) => change({ presence: e.target.value })}
                    >
                      <option value="online">Online</option>
                      <option value="physical">Physical</option>
                      <option value="both">Both</option>
                      <option value="mobile">Mobile</option>
                    </select>
                  </label>
                  <label>
                    Website
                    <input
                      type="url"
                      className={field}
                      placeholder="https://"
                      maxLength={500}
                      value={profile.website}
                      onChange={(e) => change({ website: e.target.value })}
                    />
                  </label>
                </div>
                <label className="block">
                  About this Space
                  <textarea
                    className={field}
                    rows={3}
                    maxLength={280}
                    value={profile.description}
                    onChange={(e) => change({ description: e.target.value })}
                  />
                </label>
                <label className="block">
                  Logo or photo
                  <input
                    type="file"
                    className={field}
                    accept="image/png,image/jpeg,image/webp"
                    onChange={(e) => {
                      const image = e.target.files?.[0];
                      if (!image) return;
                      if (image.size > 5 * 1024 ** 2) {
                        e.target.value = '';
                        return report('Choose a logo up to 5 MB.');
                      }
                      const reader = new FileReader();
                      setBusy(true);
                      reader.onload = () => {
                        change({ logo_url: String(reader.result) });
                        report('');
                      };
                      reader.onerror = () => report('Could not read the image.');
                      reader.onloadend = () => setBusy(false);
                      reader.readAsDataURL(image);
                    }}
                  />
                </label>
                <label className="block">
                  Or use an image URL
                  <input
                    className={field}
                    type="url"
                    placeholder="https://"
                    value={profile.logo_url.startsWith('data:') ? '' : profile.logo_url}
                    onChange={(e) => change({ logo_url: e.target.value })}
                  />
                </label>
                <label className="block">
                  Private Aura instructions
                  <textarea
                    className={field}
                    rows={3}
                    maxLength={1000}
                    value={profile.aura_instructions}
                    onChange={(e) => change({ aura_instructions: e.target.value })}
                  />
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={profile.explore_discovery}
                    onChange={(e) => change({ explore_discovery: e.target.checked })}
                  />
                  Show in Explore when live
                </label>
              </>
            )}
          </div>
          {!review && (
            <section className={box + ' space-y-3'}>
              <h3 className="font-semibold">What Aura knows</h3>
              {creating && (
                <p className={muted}>Includes the topic guide and photos. Add your own sources below.</p>
              )}
              {profile.saved?.map((s, i) => (
                <p key={i} className={muted + ' break-words'}>
                  {s.title} · {s.status}
                </p>
              ))}
              <label className="block">
                Links, one per line
                <textarea
                  className={field}
                  rows={2}
                  value={links}
                  onChange={(e) => setLinks(e.target.value)}
                />
              </label>
              <label className="block">
                Notes or FAQs
                <textarea
                  className={field}
                  rows={3}
                  maxLength={50000}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </label>
              <label className="block">
                Document or image
                {!file && (
                  <input
                    type="file"
                    className={field}
                    accept=".pdf,.docx,.txt,.md,.markdown,.png,.jpg,.jpeg,.webp"
                    onChange={(e) => setFile(e.target.files?.[0])}
                  />
                )}
              </label>
              {file && (
                <Button variant="ghost" onClick={() => setFile(undefined)}>
                  Remove {file.name}
                </Button>
              )}
              {extra && (
                <>
                  <label className="flex gap-2">
                    <input type="checkbox" checked={ingest} onChange={(e) => setIngest(e.target.checked)} />
                    Use new sources as knowledge
                  </label>
                  <label className="flex gap-2">
                    <input
                      type="checkbox"
                      checked={share}
                      onChange={(e) => allowDownload(e.target.checked)}
                    />
                    Make new originals available to visitors when live
                  </label>
                </>
              )}
            </section>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="flex justify-between gap-2">
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => {
                report('');
                if (review) showReview(false);
                else if (creating) set(undefined);
                else cancel();
              }}
            >
              <ArrowLeft size={16} />
              Back
            </Button>
            <Button key={step} type="submit" isLoading={busy}>
              {review ? (
                creating ? (
                  <>
                    <Plus size={16} />
                    Create private Space
                  </>
                ) : (
                  'Save changes'
                )
              ) : (
                'Review Space'
              )}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
