import { isSourceProcessing, SourceProcessingStatus } from '../components/SourceProcessingStatus';
import type { SourceItem } from '../components/SourceUnderstandingCard';
import { isAxiosError } from 'axios';
import { hierarchyKey, spaceBranch, spacePath, spaceItemLabel, useSpaceHierarchy } from '../api/spaces';
import React, { useRef, useState } from 'react';
import { useSpaceEntities } from '../api/entityQueries';
import { useParams, Link, useNavigate, Outlet } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { SpaceQr } from '../components/SpaceQr';
import { CopyProfileLink } from '../components/CopyProfileLink';
import { useYulloAppStore } from '../store/useYulloAppStore';
import { ImageField } from '../forms/core/ImageField';
import { IconTooltip } from '../forms/core/IconTooltip';
import { formsApi } from '../api/forms';
import { yulloOnboardingApi } from '../api/onboarding';
import { CalendarDays, Clock3, MapPin, ArrowRight, Eye, Table, Database, SlidersHorizontal, Info, Pencil, Camera } from 'lucide-react';
import { YulloAppHeader } from '../components/YulloAppHeader';
import { Locations } from '../forms/Locations';
import { BookingLinks } from '../forms/BookingLinks';
import { Subspaces } from '../forms/subspaces/Subspaces';
import { BeaconControl } from '../forms/beacon/BeaconForm';
import { FullSpaceKnowledgePreviewModal } from '../components/FullSpaceKnowledgePreviewModal';
import { UnifiedEntityManagerModal } from '../components/UnifiedEntityManagerModal';
import { VectorChunksManagerModal } from '../components/VectorChunksManagerModal';
import { getBaseDomain } from '../config';
import { presentationAccent } from './appearance/presentation/themeTokens';
import { SubspaceInfo } from '../forms/subspaces/SubspaceInfo';
import { OverviewMarkdown } from '../forms/subspaces/OverviewMarkdown';
import { useArtworkAccent } from './appearance/hooks/useArtworkAccent';

export function SpaceDashboard() {
  const { spaceId } = useParams<{ spaceId: string }>();
  const navigate = useNavigate();
  const ownerId = useYulloAppStore(state => state.user?.id);
  const [discoveryError, setDiscoveryError] = useState<{ spaceId: string; message: string } | null>(null);
  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const [publicationNotice, setPublicationNotice] = useState<{ spaceId?: string; error?: boolean; message: string } | null>(null);
  const [isEntityManagerOpen, setIsEntityManagerOpen] = useState(false);
  const [isVectorChunksOpen, setIsVectorChunksOpen] = useState(false);
  const [failedCoverUrl, setFailedCoverUrl] = useState<string | null>(null);

  const { data: identity, isLoading, error: identityError, refetch: retryIdentity } = useQuery({
    queryKey: ['identity', spaceId],
    queryFn: () => formsApi.getIdentity(spaceId!),
    enabled: !!spaceId,
  });

  const { data: sources = [] } = useQuery<SourceItem[]>({
    queryKey: ['space-sources', spaceId],
    queryFn: () => yulloOnboardingApi.getSpaceSources(spaceId!),
    enabled: !!spaceId,
    refetchInterval: query => query.state.data?.some(isSourceProcessing) ? 3000 : false,
  });
  const activeSource = sources.find(isSourceProcessing);

  const queryClient = useQueryClient();
  const logoDialog = useRef<HTMLDialogElement>(null);
  const [logoDraft, setLogoDraft] = useState<{ spaceId: string; ownerId: string; revision: number; original: string; value: string } | null>(null);
  const saveLogo = useMutation({
    mutationFn: (draft: NonNullable<typeof logoDraft>) =>
      formsApi.updateIdentity(draft.spaceId, { logo_url: draft.value, expected_revision: draft.revision }, draft.ownerId),
    onSuccess: (data, draft) => {
      if (useYulloAppStore.getState().user?.id !== draft.ownerId) return;
      queryClient.setQueryData(['identity', draft.spaceId], data);
      void queryClient.invalidateQueries({ queryKey: ['yullo', 'appearance', draft.spaceId] });
      void queryClient.invalidateQueries({ queryKey: hierarchyKey(draft.ownerId) });
      void queryClient.invalidateQueries({ queryKey: ['yullo-home'] });
      void queryClient.invalidateQueries({ queryKey: ['yullo-public-directory'] });
      logoDialog.current?.close();
    },
    onError: (error, draft) => {
      if (isAxiosError(error) && error.response?.status === 409) {
        void queryClient.invalidateQueries({ queryKey: ['identity', draft.spaceId] });
      }
    },
  });
  const logoConflict = isAxiosError(saveLogo.error) && saveLogo.error.response?.status === 409;

  function openLogoDialog() {
    if (!identity || !spaceId || !ownerId) return;
    const value = identity.logo_url || '';
    saveLogo.reset();
    setLogoDraft({ spaceId, ownerId, revision: identity.revision, original: value, value });
    logoDialog.current?.showModal();
  }

  const toggleLiveMutation = useMutation({
    mutationFn: (live: boolean) => formsApi.toggleLive(spaceId!, live, live),
    onMutate: () => setPublicationNotice(null),
    onSuccess: (data, live) => {
      setPublicationNotice({ spaceId, message: live ? "Your Space is live. Anyone with the link can open it." : "Your Space is private. Visitors can no longer open the link." });
      queryClient.setQueryData(['identity', spaceId], data);
      void queryClient.invalidateQueries({ queryKey: ['yullo', 'appearance', spaceId] });
      void queryClient.invalidateQueries({ queryKey: hierarchyKey(ownerId) });
      void queryClient.invalidateQueries({ queryKey: ['yullo-home'] });
      void queryClient.invalidateQueries({ queryKey: ['yullo-public-directory'] });
    },
    onError: (error, live) => {
      const response = isAxiosError(error) ? error.response : undefined;
      const detail = [409, 422].includes(response?.status ?? 0) ? response?.data?.detail : undefined;
      const reason = typeof detail === 'string' ? detail : typeof detail?.message === 'string' ? detail.message : undefined;
      const action = live ? 'Could not make this Space live.' : 'Could not make this Space private.';
      const nextStep = reason === 'This draft uses details that are no longer public.'
        ? 'Open Studio and remove or replace the details that can no longer be shared.'
        : reason || 'Try again. If the problem continues, reload this page.';
      void queryClient.invalidateQueries({ queryKey: ['identity', spaceId] });
      setPublicationNotice({ spaceId, error: true, message: `${action} ${nextStep}` });
    },
  });

  const discoveryMutation = useMutation({
    mutationFn: (request: { spaceId: string; revision: number; enabled: boolean; ownerId: string }) => {
      if (useYulloAppStore.getState().user?.id !== request.ownerId) throw new Error('Account changed');
      return formsApi.updateIdentity(request.spaceId, { explore_discovery: request.enabled, expected_revision: request.revision }, request.ownerId);
    },
    onMutate: () => setDiscoveryError(null),
    onSuccess: (data, request) => {
      if (useYulloAppStore.getState().user?.id !== request.ownerId) return;
      queryClient.setQueryData(['identity', request.spaceId], data);
      void queryClient.invalidateQueries({ queryKey: ['yullo-public-directory'] });
    },
    onError: (error, request) => {
      if (useYulloAppStore.getState().user?.id !== request.ownerId) return;
      const conflict = isAxiosError(error) && error.response?.status === 409;
      if (conflict) void queryClient.invalidateQueries({ queryKey: ['identity', request.spaceId] });
      setDiscoveryError({ spaceId: request.spaceId, message: conflict ? 'Settings changed. Please try again.' : 'Could not save app discovery. Please try again.' });
    },
  });

  const entities = useSpaceEntities(spaceId!);
  const hierarchy = useSpaceHierarchy();
  const branch = spaceBranch(hierarchy.data ?? [], spaceId);
  const publicPath = spacePath(branch, identity?.slug);

  const currentNode = branch[branch.length - 1];
  const isChild = !!currentNode?.parent_space_id;
  const isEvent = isChild && currentNode.space_type === 'event';
  const itemLabel = spaceItemLabel(currentNode?.space_type || 'item', currentNode?.type_label || identity?.type_label);
  const itemTitle = itemLabel.charAt(0).toUpperCase() + itemLabel.slice(1);
  const approved = (entities.data ?? []).filter(item => item.is_active && ['owner_confirmed', 'source_authoritative'].includes(item.review_status));
  const event = approved.find(item => item.entity_type === 'event' && item.identity_key === 'space-event')
    ?? approved.find(item => item.entity_type === 'event' && item.payload_json.title === identity?.display_name);
  const venue = approved.find(item => item.entity_type === 'location' && item.id === event?.payload_json.location_entity_id)
    ?? approved.find(item => item.entity_type === 'location' && item.identity_key === 'event-venue');
  const savedContext = identity?.event_context;
  const startValue = event?.payload_json.starts_at || savedContext?.starts_at;
  const start = startValue ? new Date(startValue) : null;
  const validStart = start && !Number.isNaN(start.getTime()) ? start : null;
  const venueLabel = venue ? (venue.payload_json.is_remote ? 'Online / Remote' : venue.payload_json.address)
    : savedContext?.location_mode === 'online' ? 'Online / Remote' : savedContext?.place;

  const isLive = identity?.status === 'live';
  const appearance = identity?.presentation_config;
  const inferredAccent = useArtworkAccent(isChild && (!appearance || appearance.presentationSource === 'default') && !appearance?.accentColor ? identity?.logo_url : null);
  const artworkAccent = isChild && appearance && (appearance.presentationSource !== 'default' || appearance.accentColor)
    ? presentationAccent(appearance).solid : inferredAccent;

  if (!identity && identityError) {
    const status = isAxiosError(identityError) ? identityError.response?.status : undefined;
    const unavailable = status === 403 || status === 404 || status === 422;
    return <div className="yullo-app min-h-screen bg-[var(--canvas)] text-[var(--text-primary)]">
      <YulloAppHeader />
      <main role="alert" className="mx-auto max-w-4xl px-6 py-12">
        <h1 className="text-2xl font-semibold">{unavailable ? 'Space unavailable' : 'Could not load this Space'}</h1>
        <p className="mt-2 text-[var(--text-secondary)]">{unavailable
          ? 'Check the link or open a Space from Home.' : 'Try again in a moment.'}</p>
        <div className="mt-5 flex gap-4">
          {!unavailable && <button type="button" onClick={() => void retryIdentity()} className="underline">Try again</button>}
          <Link to="/yullo/home" className="underline">Go to Home</Link>
        </div>
      </main>
    </div>;
  }

  return (
    <div className="yullo-app min-h-screen bg-[var(--canvas)] text-[var(--text-primary)] font-[Instrument_Sans]">
      <YulloAppHeader spaceId={spaceId} />
      <div key={spaceId} className="yullo-dashboard-enter max-w-4xl mx-auto p-6 pt-12 pb-24" style={{ '--space-accent': artworkAccent || 'var(--border)' } as React.CSSProperties}>

        <div className={`mb-8 flex flex-col gap-6 sm:flex-row sm:items-center ${isChild ? 'rounded-2xl border border-[color-mix(in_srgb,var(--space-accent)_24%,var(--border))] bg-[linear-gradient(125deg,color-mix(in_srgb,var(--space-accent)_28%,var(--surface))_0%,color-mix(in_srgb,var(--space-accent)_12%,var(--surface))_55%,var(--surface)_100%)] p-5 sm:p-6' : ''}`}>
        {isChild && identity?.logo_url && identity.logo_url !== failedCoverUrl && (
            <img
              key={identity.logo_url}
              src={identity.logo_url}
              alt={`${identity.display_name || 'Space'} cover`}
              className="max-h-64 w-auto max-w-full shrink-0 self-center rounded-xl object-contain sm:max-w-[40%]"
              onError={() => setFailedCoverUrl(identity.logo_url!)}
            />
        )}
        <div className={`relative min-w-0 w-full flex-1 ${isChild ? "pr-28" : "pr-14"}`}>
          {spaceId && identity && <div className="absolute right-0 top-0 flex items-center gap-2">{isChild && <BeaconControl spaceId={spaceId} title={identity.display_name} cover={identity.logo_url} locations={approved} />}<Subspaces key={`subspaces:${spaceId}`} spaceId={spaceId} /></div>}
          <div className="flex items-center gap-3">
            {identity && spaceId && <button type="button" onClick={openLogoDialog}
              aria-label={identity.logo_url ? 'Change Space logo' : 'Add Space logo'}
              title={identity.logo_url ? 'Change Space logo' : 'Add Space logo'}
              className="relative grid h-12 w-12 shrink-0 place-items-center rounded-full border border-[var(--border)] bg-[var(--surface-soft)] font-semibold hover:border-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            >
              {identity.logo_url && identity.logo_url !== failedCoverUrl
                ? <img src={identity.logo_url} alt="" className="h-full w-full rounded-full object-cover" onError={() => setFailedCoverUrl(identity.logo_url!)} />
                : <span aria-hidden="true">{(identity.display_name || 'Space').trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('').toUpperCase()}</span>}
              <span className="absolute -bottom-1 -right-1 rounded-full border border-[var(--border)] bg-[var(--surface)] p-1"><Camera size={12} aria-hidden="true" /></span>
            </button>}
            <h1 className="min-w-0 text-[28px] md:text-[36px] font-[Satoshi] font-medium tracking-tight text-[var(--text-primary)]">
              {identity ? (
                <Link
                  to={`/yullo/spaces/${spaceId}/identity/edit`}
                  aria-label={`Edit Space name: ${identity.display_name || 'Unnamed Space'}`}
                  title="Click to edit Space name"
                  className="group inline-flex max-w-full items-center gap-3 rounded-lg text-inherit hover:text-[var(--accent-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)]"
                >
                  <span className="break-words min-w-0">{identity.display_name || 'Unnamed Space'}</span>
                  <Pencil aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-muted)] group-hover:text-[var(--accent-ink)]" />
                </Link>
              ) : isLoading ? 'Loading Space...' : 'Unnamed Space'}
            </h1>
          </div>
          {identity?.slug?.startsWith('draft-') && (
            <Link className="inline-flex min-h-11 items-center text-[var(--accent-ink)] underline" to={`/yullo/spaces/${spaceId}/identity/edit`}>Set a public address to go live</Link>
          )}
          {identity && spaceId && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-3 mt-3">
              {publicPath && <div className="inline-flex min-w-0 max-w-full items-center gap-1">
                <a
                  href={`/${publicPath}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={`${getBaseDomain()}/${publicPath}`}
                  className="inline-flex min-w-0 max-w-full items-center text-[15px] font-[Instrument_Sans] text-[var(--network-cyan,var(--accent-solid))] hover:underline"
                >
                  <span className="truncate">{getBaseDomain()}/{publicPath}</span>
                  <ArrowRight className="shrink-0 w-4 h-4 ml-1 opacity-70 transform -rotate-45" />
                </a>
                {isLive && spaceId && branch[0]?.parent_space_id === null &&
                  branch.every(node => node.active && node.status === 'live') && (
                    <CopyProfileLink compact key={publicPath} spaceId={spaceId} url={new URL('/' + publicPath, window.location.origin).href} />
                  )}
              </div>}
              <SpaceQr key={spaceId} spaceId={spaceId} name={identity.display_name || 'Space'} profileLogo={identity.logo_url}
                live={isLive && branch.length > 0 && branch.every(node => node.active && node.status === 'live')} />

              <div className="flex items-center gap-2">
                <span className={`flex items-center gap-1.5 text-[14px] font-[Instrument_Sans] font-medium ${isLive ? 'text-[#10b981]' : 'text-[var(--text-secondary)]'}`}>
                  {isLive ? (
                    <><span className="w-2 h-2 rounded-full bg-[#10b981]"></span> Live</>
                  ) : (
                    <><span className="w-2 h-2 rounded-full border border-current"></span> Private</>
                  )}
                </span>
                <button type="button" onClick={() => toggleLiveMutation.mutate(!isLive)}
                  disabled={toggleLiveMutation.isPending || discoveryMutation.isPending}
                  className="inline-flex min-h-8 shrink-0 items-center rounded-md px-2 text-xs font-semibold text-[var(--accent-solid)] hover:bg-[var(--surface-soft)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent)] disabled:opacity-50">
                  {toggleLiveMutation.isPending ? 'Updating…' : isLive ? 'Make private' : 'Make live'}
                </button>
              </div>
            </div>
          )}
          {publicationNotice && publicationNotice.spaceId === spaceId && (
            <p role={publicationNotice.error ? 'alert' : 'status'}
              className={`mt-2 text-sm ${publicationNotice.error ? 'text-[var(--critical)]' : 'text-[var(--text-secondary)]'}`}>
              {publicationNotice.message}
            </p>
          )}
          {identity && spaceId && <div className="mt-5 max-w-sm border-t border-[var(--border)] pt-4">
            <div className="flex items-center gap-2">
              <span id={`app-discovery-${spaceId}`} className="text-sm font-medium">Show in Explore</span>
              <IconTooltip label="Who can discover this app?" description="When enabled, this page can appear in Explore apps once it and its parent pages are live. Turning it off removes the Explore listing; the public link still works. Each subspace has its own setting.">
                <button type="button" aria-label="About app discovery" className="flex h-8 w-8 items-center justify-center rounded-full text-[var(--text-secondary)] hover:bg-[var(--surface-soft)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent)]"><Info size={15} /></button>
              </IconTooltip>
              <button type="button" role="switch" aria-checked={identity.explore_discovery === true} aria-labelledby={`app-discovery-${spaceId}`} aria-describedby={`app-discovery-description-${spaceId}`} aria-busy={discoveryMutation.isPending || undefined}
                disabled={!ownerId || discoveryMutation.isPending || toggleLiveMutation.isPending}
                onClick={() => { if (ownerId) discoveryMutation.mutate({ spaceId, ownerId, revision: identity.revision, enabled: !identity.explore_discovery }); }}
                className="ml-auto flex min-h-11 min-w-11 items-center justify-center rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] disabled:cursor-wait disabled:opacity-50">
                <span className={`flex h-6 w-11 items-center rounded-full border p-0.5 ${identity.explore_discovery ? 'border-[var(--accent)] bg-[var(--accent-solid)]' : 'border-[var(--border-hover)] bg-[var(--surface-soft)]'}`}>
                  <span className={`h-4 w-4 rounded-full shadow-sm motion-safe:transition-transform motion-safe:duration-150 ${identity.explore_discovery ? 'translate-x-5 bg-[var(--accent-on-solid)]' : 'translate-x-0 bg-[var(--text-secondary)]'}`} />
                </span>
              </button>
            </div>
            <p id={`app-discovery-description-${spaceId}`} className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">{discoveryMutation.isPending ? 'Saving discovery setting…' : 'When this is off, anyone with the live link can still open the page. Choose Make private next to the Space link to hide the page.'}</p>
            {discoveryError?.spaceId === spaceId && <p role="alert" className="mt-2 text-xs text-[var(--critical)]">{discoveryError.message}</p>}
          </div>}
        </div>
        </div>


        {isChild && <section className="mb-6 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <p className="flex items-center gap-2 text-xs font-semibold text-[var(--text-secondary)]">{isEvent && <CalendarDays size={16} aria-hidden="true" />}{currentNode.space_type.charAt(0).toUpperCase() + currentNode.space_type.slice(1)} · Part of {branch[branch.length - 2]?.name}</p>
          <p className="mt-2 text-xs text-[var(--text-secondary)]">Changes here apply only to this {itemLabel}.</p>
          {identity?.description && <OverviewMarkdown text={identity.description} className="mt-3 text-sm" />}
          <div className="mt-4"><SubspaceInfo fields={identity?.subspace_fields} /></div>
          {isEvent && <div className="mt-4 flex flex-wrap gap-x-6 gap-y-3 text-sm text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-2"><CalendarDays size={16} aria-hidden="true" />{validStart ? validStart.toLocaleDateString(undefined, { dateStyle: 'medium' }) : 'Date to be confirmed'}</span>
            {validStart && <span className="inline-flex items-center gap-2"><Clock3 size={16} aria-hidden="true" />{validStart.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', hour12: true, timeZoneName: 'short' })}</span>}
            <span className="inline-flex min-w-0 items-center gap-2"><MapPin size={16} className="shrink-0" aria-hidden="true" />{venueLabel || 'Location to be confirmed'}</span>
          </div>}
        </section>}
        <div className="space-y-0 divide-y divide-[var(--border)] border-t border-b border-[var(--border)]">
          

          {/* Row 1: Identity */}
          <div className="flex flex-col md:flex-row md:items-center justify-between py-6 gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-1">
                <h3 className="font-[Satoshi] font-medium text-[18px] text-[var(--text-primary)]">{isChild ? `${itemTitle} details` : 'Identity'}</h3>
                {identity?.display_name && (
                  <span className="w-2 h-2 rounded-full bg-[#10b981]"></span>
                )}
              </div>
              <p className="text-[15px] font-[Instrument_Sans] text-[var(--text-secondary)]">
                {isChild ? `Update this ${itemLabel}’s name, description and public link.` : 'Manage your space name, handle, description, and presence.'}
              </p>
            </div>
            <button 
              onClick={() => navigate(`/yullo/spaces/${spaceId}/identity/edit`)}
              className="px-5 py-2.5 rounded-lg text-[15px] font-[Instrument_Sans] font-medium bg-[var(--accent-solid)] text-[var(--accent-on-solid)] hover:opacity-90 border border-transparent transition-colors self-start md:self-auto"
            >
              {isChild ? `Edit ${itemLabel}` : 'Edit'}
            </button>
          </div>
          
          {/* Row 2: Knowledge & Details */}
          <div className={`flex flex-col md:flex-row md:items-center justify-between py-6 gap-4 border-t border-[var(--border)] ${activeSource ? 'bg-[var(--accent-soft)] ring-1 ring-inset ring-[var(--accent-soft)] rounded-lg px-3' : ''}`}>
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-1">
                <h3 className="font-[Satoshi] font-medium text-[18px] text-[var(--text-primary)]">{isChild ? `What Aura knows about this ${itemLabel}` : 'What Aura knows'}</h3>
              </div>
              <p className="text-[15px] font-[Instrument_Sans] text-[var(--text-secondary)]">
                {isChild ? `Add information, files and FAQs so Aura can answer questions about this ${itemLabel}.` : 'Manage links, files, text notes, and FAQs for Aura to learn from.'}
              </p>
              {activeSource && <SourceProcessingStatus label={activeSource.stage || 'Reading your sources…'} />}
            </div>
            <div className="flex items-center gap-2 self-start md:self-auto">
              <button 
                onClick={() => setIsEntityManagerOpen(true)}
                className="h-10 w-10 rounded-lg bg-[var(--surface-soft)] text-[var(--text-primary)] hover:bg-[var(--border)] border border-[var(--border)] transition-colors cursor-pointer flex items-center justify-center"
                title="All Entities & Statuses (Sheets View)"
                aria-label="All Entities & Statuses Sheet"
              >
                <Table className="w-4 h-4 text-emerald-500" />
              </button>
              <button 
                onClick={() => setIsVectorChunksOpen(true)}
                className="h-10 w-10 rounded-lg bg-[var(--surface-soft)] text-[var(--text-primary)] hover:bg-[var(--border)] border border-[var(--border)] transition-colors cursor-pointer flex items-center justify-center"
                title="Vector Chunks & Embeddings (Sheets View)"
                aria-label="Vector Chunks Sheet"
              >
                <Database className="w-4 h-4 text-sky-500" />
              </button>
              <button 
                onClick={() => setIsPreviewOpen(true)}
                className="h-10 w-10 rounded-lg bg-[var(--surface-soft)] text-[var(--text-primary)] hover:bg-[var(--border)] border border-[var(--border)] transition-colors cursor-pointer flex items-center justify-center"
                title="Preview Full Space Knowledge"
                aria-label="Preview Knowledge"
              >
                <Eye className="w-4 h-4 text-[var(--accent-ink,#3b82f6)]" />
              </button>
              <button 
                onClick={() => navigate(`/yullo/spaces/${spaceId}/aura-knowledge`)}
                className="h-10 w-10 rounded-lg bg-[var(--accent-solid)] text-[var(--accent-on-solid)] hover:opacity-90 border border-transparent transition-colors cursor-pointer flex items-center justify-center"
                title="Manage Knowledge Sources"
                aria-label="Manage Sources"
              >
                <SlidersHorizontal className="w-4 h-4" />
              </button>
            </div>
          </div>

          {spaceId && identity && <BookingLinks key={`booking:${spaceId}`} spaceId={spaceId} spaceName={identity.display_name} itemLabel={isChild ? itemLabel : undefined} />}




          {/* Row 3: Appearance */}
          <div className="flex flex-col md:flex-row md:items-center justify-between py-6 gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-1">
                <h3 className="font-[Satoshi] font-medium text-[18px] text-[var(--text-primary)]">{isChild ? `${itemTitle} page design` : 'Appearance'}</h3>
              </div>
              <p className="text-[15px] font-[Instrument_Sans] text-[var(--text-secondary)]">
                {isChild ? `Customize how this ${itemLabel} looks to visitors.` : 'Shape the visual personality of your public Yullo Link.'}
              </p>
            </div>
            <button
              onClick={() => navigate(`/yullo/spaces/${spaceId}/appearance`)}
              className="px-5 py-2.5 rounded-lg text-[15px] font-[Instrument_Sans] font-medium transition-colors self-start md:self-auto bg-[var(--accent-solid)] text-[var(--accent-on-solid)] hover:opacity-90"
            >
              {isChild ? `Customize ${itemLabel}` : 'Open studio'}
            </button>
          </div>

          {identity && spaceId && <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] py-6">
            <div>
              <h3 className="font-semibold">Visitor conversations</h3>
              <p className="text-sm text-[var(--text-secondary)]">See recent conversation activity for this Space.</p>
            </div>
            <Link to={`/yullo/spaces/${spaceId}/conversations`} className="rounded-lg border border-[var(--border)] px-4 py-2 text-sm font-medium hover:bg-[var(--surface-soft)]">View conversations</Link>
          </div>}
          {spaceId && identity && <Subspaces key={`content:${spaceId}`} spaceId={spaceId} display="sections" />}


        </div>
        {spaceId && identity && <Locations key={`locations:${spaceId}`} spaceId={spaceId} eventContext={isEvent ? savedContext : undefined} itemLabel={isChild ? itemLabel : undefined} />}
      </div>
      <dialog key={spaceId} ref={logoDialog} aria-labelledby="dashboard-logo-title"
        onCancel={event => { if (saveLogo.isPending) event.preventDefault(); }}
        onClose={() => setLogoDraft(null)}
        className="m-auto max-h-[90dvh] w-[min(92vw,440px)] overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 text-[var(--text-primary)] backdrop:bg-black/60">
        <h2 id="dashboard-logo-title" className="mb-4 text-lg font-semibold">Space logo</h2>
        {logoDraft?.spaceId === spaceId && logoDraft && <>
          <ImageField cropLogo value={logoDraft.value} disabled={saveLogo.isPending}
            onChange={value => setLogoDraft(current => current ? { ...current, value } : current)} />
          {saveLogo.isError && <p role="alert" className="mt-3 text-sm text-[var(--critical)]">
            {logoConflict ? 'Space settings changed. Close and reopen to get the latest logo.'
              : 'Could not save the logo. Check the image and try again.'}
          </p>}
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" disabled={saveLogo.isPending} onClick={() => logoDialog.current?.close()}
              className="rounded-lg border border-[var(--border)] px-4 py-2 text-sm">Cancel</button>
            <button type="button" disabled={saveLogo.isPending || logoConflict || logoDraft.value === logoDraft.original}
              onClick={() => saveLogo.mutate(logoDraft)}
              className="rounded-lg bg-[var(--accent-solid)] px-4 py-2 text-sm font-semibold text-[var(--accent-on-solid)] disabled:opacity-50">
              {saveLogo.isPending ? 'Saving…' : 'Save logo'}
            </button>
          </div>
        </>}
      </dialog>
      <Outlet />

      <FullSpaceKnowledgePreviewModal
        isOpen={isPreviewOpen}
        onClose={() => setIsPreviewOpen(false)}
        spaceName={identity?.display_name || 'Space Knowledge'}
        slug={identity?.slug}
        purpose={identity?.purpose}
        category={identity?.category}
        presence={identity?.presence}
        website={identity?.website}
        description={identity?.description}
        logoUrl={identity?.logo_url}
        sources={sources}
      />

      {spaceId && (
        <UnifiedEntityManagerModal
          isOpen={isEntityManagerOpen}
          onClose={() => setIsEntityManagerOpen(false)}
          spaceId={spaceId}
          spaceName={identity?.display_name || 'Space'}
        />
      )}

      {spaceId && (
        <VectorChunksManagerModal
          isOpen={isVectorChunksOpen}
          onClose={() => setIsVectorChunksOpen(false)}
          spaceId={spaceId}
          spaceName={identity?.display_name || 'Space'}
        />
      )}
    </div>
  );
}
