import { SpaceQA } from '../../components/qa/SpaceQA'
import { PortfolioReviewSlot } from './components/AuraIntro'
import { SpaceReviews } from '../../components/SpaceReviews'
import { useEffect, useId, useMemo, useRef, useState, type CSSProperties } from 'react'
import type { PublicSpace } from '../../services/aura/types'
import { useAuraChat } from '../../hooks/useAuraChat'
import { useChatAccount } from '../../hooks/useChatAccount'
import { auraAccountsEnabled } from '../../services/aura'
import { resolvePresentationConfig } from '../appearance/presentation/presentationResolver'
import { eventArtworkThemeStyle, presentationThemeStyle } from '../appearance/presentation/themeTokens'
import { useSectionEditor } from '../appearance/preview/SectionEditorContext'
import { useArtworkAccent } from '../appearance/hooks/useArtworkAccent'
import { AuraExperience } from './components/AuraExperience'
import { PublicHeader } from './components/PublicHeader'
import { PublicNetworkBackground } from './components/PublicNetworkBackground'
import { ReaderChat } from './components/ReaderPage'
import { ConversationSidebar } from './components/ConversationSidebar'
import type { AuraViewState } from './PublicYulloLink'

import { AppearancePreviewContent } from '../appearance/preview/types'

interface PublicSpaceExperienceProps {
  space: PublicSpace
  presentationOverride?: PublicSpace['presentationConfig']
  preview?: boolean
  openHistory?: boolean
  previewContent?: AppearancePreviewContent
}

export function PublicSpaceExperience({ space: source, presentationOverride, preview = false, previewContent, openHistory = false }: PublicSpaceExperienceProps) {
  const space = useMemo(() => {
    const description = source.description?.replace(/(?:^|\s+[-–—]\s+)See Instagram photos and videos from [^\n]*?\(@[\w.]+\)\.?[ \t]*(?=\n|$)/im, '').trim()
    return description === source.description ? source : { ...source, description: description || '' }
  }, [source])
  const [viewState, setViewState] = useState<AuraViewState>('empty')
  const [networkPulse, setNetworkPulse] = useState(0)
  const [identityVisible, setIdentityVisible] = useState(true)
  const [historyOpen, setHistoryOpen] = useState(openHistory)
  const [conversationViewKey, setConversationViewKey] = useState(0)
  const [reviewSlot, setReviewSlot] = useState<HTMLSpanElement | null>(null)
  const historyId = useId()
  const accountEnabled = !preview && auraAccountsEnabled
  const account = useChatAccount(accountEnabled)
  const [signingOut, setSigningOut] = useState(false)
  const chat = useAuraChat(space, { persist: !preview, network: !preview, accountId: account.user?.id, authReady: account.ready })
  const signInHref = accountEnabled ? `/yullo/auth?intent=chat&returnTo=${encodeURIComponent(window.location.pathname + window.location.search + window.location.hash)}` : undefined
  const accountName = account.user ? account.user.full_name || account.user.email || 'Yullo account' : undefined
  const previousAccount = useRef<string | null | undefined>(undefined)
  useEffect(() => {
    if (!account.ready) return
    const id = account.user?.id || null
    if (previousAccount.current !== undefined && previousAccount.current !== id) {
      setConversationViewKey(key => key + 1)
      setViewState('empty')
      setIdentityVisible(true)
      setHistoryOpen(false)
    }
    previousAccount.current = id
  }, [account.ready, account.user?.id])
  const savedPresentation = resolvePresentationConfig(presentationOverride || space.presentationConfig)
  const artworkColor = useArtworkAccent(space.isSubspace ? space.heroAsset?.url || space.avatarUrl : null)
  const inferredAccent = savedPresentation.presentationSource === 'default' && !savedPresentation.accentColor ? artworkColor : undefined
  const presentation = inferredAccent ? { ...savedPresentation, accentColor: inferredAccent } : savedPresentation
  const assetId = presentation.hero.assetId
  const heroAssetUrl = presentation.hero.visible === false ? undefined : assetId
    ? preview
      ? space.heroAsset?.url || `/api/v1/yullo/spaces/${space.id}/appearance/assets/${assetId}/content`
      : space.heroAsset?.url || `/api/v1/yullo/public/assets/${assetId}`
    : space.isSubspace || presentation.hero.layout !== 'centered' || presentation.backgroundTreatment === 'image' ? space.avatarUrl : undefined
  const usesBackgroundImage = !space.isSubspace && Boolean(heroAssetUrl) && (presentation.backgroundTreatment === 'image' || presentation.hero.layout === 'image_background')
  const editor = useSectionEditor()
  const hasPrivateBookings = space.purpose === 'creator' && editor?.bookingPreview?.some(link => !link.visibleOnPage)
  const headerIdentity = !hasPrivateBookings && !space.isSubspace && !assetId && !usesBackgroundImage
    && !space.pageDetails?.locationLabel && !space.locationLabel && !space.bookingLinks?.length && !space.subspaceFields
    && presentation.sections.some(section => section.type === 'identity' && section.visible)
  const themeStyle = presentationThemeStyle(presentation)
  const isEvent = space.pageDetails?.spaceType === 'event'
  const eventHalo = isEvent && !usesBackgroundImage && presentation.networkIntensity !== 'none'
  const immersiveEvent = space.isSubspace && isEvent &&
    presentation.hero.layout === 'image_background' && Boolean(heroAssetUrl)
  if (immersiveEvent && !presentation.backgroundColor) {
    Object.assign(themeStyle, eventArtworkThemeStyle(presentation, artworkColor))
  } else if (space.isSubspace && presentation.backgroundTreatment === 'image') {
    themeStyle['--presentation-canvas'] = `color-mix(in srgb, var(--presentation-artwork-accent) 8%, ${themeStyle['--presentation-canvas']})`
  }

  if (eventHalo && !presentation.haloColor && !presentation.accentColor && artworkColor) {
    themeStyle['--presentation-halo'] = artworkColor
  }

  const handleMessageSent = () => {
    if (viewState === 'empty') {
      setViewState('transitioning')
      window.setTimeout(() => setViewState('conversation'), 220)
    }
    setNetworkPulse((value) => value + 1)
  }

  return (
    <ReaderChat.Provider value={{ preview, busy: chat.isSending || signingOut, send: (question, selection) => {
      setHistoryOpen(false)
      handleMessageSent()
      void chat.sendMessage(question, selection)
    } }}>
    <div
      className={`yullo-public relative w-full overflow-hidden bg-[var(--presentation-canvas)] text-[var(--presentation-text)] font-[Instrument_Sans] transition-colors duration-200 ${preview ? 'h-full min-h-0' : 'min-h-[100dvh]'}`}
      style={{ ...themeStyle, '--presentation-artwork-accent': artworkColor || 'var(--presentation-accent)' } as CSSProperties}
      data-theme-preset={presentation.themePreset}
      data-density={presentation.visualDensity}
      data-preview={preview || undefined}
    >
      {usesBackgroundImage && (
        <div className="absolute inset-0 z-0" aria-hidden="true">
          <img src={heroAssetUrl} alt="" className="h-full w-full object-cover opacity-35" />
          <div className="absolute inset-0 bg-[linear-gradient(180deg,var(--presentation-canvas)_0%,transparent_42%,var(--presentation-canvas)_100%)]" />
        </div>
      )}
      <div className={`${preview ? 'absolute' : 'fixed'} inset-0 z-0 pointer-events-none`}>
        {eventHalo ? (
          <div aria-hidden="true" className="aura-event-halo" data-intensity={presentation.networkIntensity}
            data-active={viewState === 'empty'} />
        ) : presentation.haloColor && presentation.networkIntensity !== 'none' && (
          <div aria-hidden="true" className="absolute inset-0" style={{
            opacity: presentation.networkIntensity === 'very_low' ? .12 : .24,
            background: 'radial-gradient(ellipse at 80% 14%, var(--presentation-halo), transparent 55%), radial-gradient(ellipse at 8% 85%, var(--presentation-halo), transparent 45%)',
          }} />
        )}
        <PublicNetworkBackground
          state={viewState === 'conversation' ? 'conversation' : 'empty'}
          pulseKey={networkPulse}
          intensity={presentation.networkIntensity}
        />
      </div>
      <div className={`relative z-10 flex flex-col pb-[env(safe-area-inset-bottom)] ${preview ? 'h-full' : 'h-[100dvh]'}`}>
        <PublicHeader space={space} identityVisible={identityVisible} headerIdentity={headerIdentity}
          signInHref={signInHref} accountName={accountName} busy={chat.isSending || signingOut}
          historyOpen={historyOpen} historyId={historyId}
          onHistoryToggle={preview && !space.ownerPreview ? undefined : () => {
            if (!preview) chat.refreshHistory()
            setHistoryOpen(open => !open)
          }} />
        {account.error && <p role="status" className="px-6 py-2 text-sm text-[var(--presentation-muted)]">{account.error} <button type="button" onClick={account.retry} className="underline">Try again</button></p>}
        {!account.error && (!account.ready || chat.isRestoring) && <p role="status" className="px-6 py-2 text-sm text-[var(--presentation-muted)]">Opening your chat…</p>}
        {chat.historyError && <p role="status" className="px-6 py-2 text-sm text-[var(--presentation-muted)]">{chat.historyError} <button type="button" onClick={() => { void chat.refreshHistory(); setHistoryOpen(true) }} className="underline">View chats</button></p>}
        <PortfolioReviewSlot.Provider value={(preview || accountEnabled) ? setReviewSlot : null}>
          <AuraExperience
            key={conversationViewKey}
            questions={space.id && (preview || (accountEnabled && account.ready)) ?
              <SpaceQA spaceId={space.id} view={preview ? 'preview' : 'public'} signInHref={signInHref} slot={reviewSlot} /> : null}
            reviews={presentation.reviewsEnabled && space.id && (preview || (accountEnabled && account.ready)) ?
              <SpaceReviews key={space.id + account.user?.id} spaceId={space.id} view={preview ? 'preview' : 'public'} signInHref={signInHref} reviewSlot={reviewSlot} /> : null}
            space={space}
            headerIdentity={headerIdentity}
            presentation={presentation}
            heroAssetUrl={usesBackgroundImage ? undefined : heroAssetUrl}
            heroAssetAltText={space.heroAsset?.altText || ''}
            viewState={viewState}
            chat={chat}
            onMessageSent={handleMessageSent}
            onIdentityVisibilityChange={setIdentityVisible}
            previewContent={previewContent || space.landingContent}
          />
        </PortfolioReviewSlot.Provider>
      </div>
      {(!preview || space.ownerPreview) && <ConversationSidebar
        id={historyId}
        spaceId={preview ? undefined : space.id}
        previewFiles={preview ? space.readerResources || [] : undefined}
        open={historyOpen}
        onOpenChange={setHistoryOpen}
        history={chat.history}
        conversationId={chat.conversationId}
        isSending={chat.isSending || signingOut}
        accountName={accountName}
        signInHref={signInHref}
        loading={chat.historyLoading || chat.isRestoring}
        hasMore={Boolean(chat.historyBefore)}
        onLoadMore={() => void chat.loadMoreHistory()}
        onRetry={chat.retryHistory}
        error={chat.historyError}
        onSignOut={async () => {
          if (chat.isSending || signingOut) return
          setSigningOut(true)
          try { await account.signOut() } finally { setSigningOut(false) }
        }}
        onSelect={async id => {
          if (id === chat.conversationId) {
            setHistoryOpen(false)
          } else if (await chat.selectConversation(id)) {
            setViewState('conversation')
            setConversationViewKey(key => key + 1)
            setHistoryOpen(false)
          }
        }}
        onNew={() => {
          if (!chat.newConversation()) return
          setViewState('empty')
          setIdentityVisible(true)
          setConversationViewKey(key => key + 1)
          setHistoryOpen(false)
        }}
      />}
    </div>
    </ReaderChat.Provider>
  )
}
