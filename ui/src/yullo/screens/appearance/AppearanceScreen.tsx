import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Redo2, Undo2 } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate, useParams } from 'react-router-dom'
import { appearanceApi, type AppearanceAsset, type AppearanceCandidate, type AppearanceRebuildLayoutResponse, type AppearanceResponse } from '../../api/appearance'
import { formsApi } from '../../api/forms'
import { YulloAppHeader } from '../../components/YulloAppHeader'
import { AppearanceCanvas } from './components/AppearanceCanvas'
import { PublicResourceToggle } from '../../components/PublicResourceToggle'
import { readerSelection, resourceTitle } from '../public/components/CollectionReader'
import { AppearanceHeader } from './components/AppearanceHeader'
import type { PreviewTarget } from './preview/SubspaceSample'
import { AppearanceInspector } from './components/inspector/AppearanceInspector'
import { MobileModeSwitcher, type MobileMode } from './components/MobileModeSwitcher'
import type { PreviewDevice } from './components/DeviceSwitcher'
import { useAppearanceHistory } from './hooks/useAppearanceHistory'
import { useUnsavedChangesGuard } from './hooks/useUnsavedChangesGuard'
import { defaultPresentationConfig } from './presentation/schema'
import type { SpacePurpose } from './presentation/presets'
import type { AppearancePreviewItem, PreviewSectionType } from './preview/types'
import { useAppearancePreview } from './preview/useAppearancePreview'
import { createAppearancePreviewFixtures } from './preview/fixtures'
import { mergeAppearancePreview } from './preview/mergePreviewContent'
import { SectionDataModal } from './preview/SectionDataModal'
import { LayoutConfirmModal } from './preview/LayoutConfirmModal'
import { AssetPickerModal, type ImagePickerTarget } from './components/AssetPickerModal'
import './appearance.css'
import './appearance2.css'
import { SectionEditorContext } from './preview/SectionEditorContext'
import { sectionExamples } from './preview/sectionExamples'
import { resolvePresentationConfig } from './presentation/presentationResolver'

export function AppearanceScreen({ studio = false }: { studio?: boolean }) {
  const { spaceId = '' } = useParams<{ spaceId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['yullo', 'appearance', spaceId],
    queryFn: () => appearanceApi.get(spaceId),
    refetchInterval: q => q.state.data?.waitingForKnowledge ? 5000 : false,
    enabled: Boolean(spaceId),
  })
  const history = useAppearanceHistory(defaultPresentationConfig())
  const loadedRevision = useRef<number | null>(null)
  const loadedSpace = useRef('')
  const loadedConfig = useRef('')
  const currentSpace = useRef(spaceId)
  currentSpace.current = spaceId
  const [deviceOverride, setDevice] = useState<PreviewDevice | null>(null)
  const [tableSelection, setTableSelection] = useState<{ id: string; index: number }>()
  const [sample, setSample] = useState<PreviewTarget>()
  const stage = useRef<HTMLDivElement>(null)
  const designScroll = useRef(0)
  const lastTool = useRef<HTMLElement | null>(null)
  const [mobileMode, setMobileMode] = useState<MobileMode>('preview')
  const [isCompactLayout, setIsCompactLayout] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia('(max-width: 899px)').matches,
  )
  const device = deviceOverride ?? (studio || isCompactLayout ? 'mobile' : 'desktop')
  const modeChanged = useRef(false)
  const switchMode = (mode: MobileMode) => {
    if (mode === mobileMode) return
    if (studio && isCompactLayout) {
      modeChanged.current = true
      if (mode === 'preview') designScroll.current = window.scrollY
    }
    setMobileMode(mode)
  }
  useLayoutEffect(() => {
    if (!modeChanged.current) return
    modeChanged.current = false
    if (mobileMode === 'preview') stage.current?.scrollIntoView({ block: 'start' })
    else {
      window.scrollTo({ top: designScroll.current })
      // Focusing the sticky switch can move the document before the click.
      // Keep the last control clear of both the navigation and the save bar.
      lastTool.current?.scrollIntoView({ block: 'nearest' })
    }
  }, [mobileMode])

  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [assetError, setAssetError] = useState('')
  const [assetNotice, setAssetNotice] = useState('')
  const [imagePickerTarget, setImagePickerTarget] = useState<(ImagePickerTarget & { review?: boolean }) | null>(null)
  const [modifiedSectionTypes, setModifiedSectionTypes] = useState<Set<PreviewSectionType>>(new Set())
  const [discardSavedDraft, setDiscardSavedDraft] = useState(false)

  const spaceSummary = useMemo(() => {
    return { name: query.data?.space.displayName || 'This Space' }
  }, [query.data])

  const {
    state: previewState,
    generatePreview,
    clearPreview,
    clearSectionDraft,
    updateItemImage,
    updateSectionHeading,
    updateSectionItem,
    setPreviewContent,
  } = useAppearancePreview(spaceId, history.draft)
  const [layoutModalData, setLayoutModalData] = useState<AppearanceRebuildLayoutResponse | null>(null)
  const [isRebuildingLayout, setIsRebuildingLayout] = useState(false)
  const [isLayoutModalOpen, setIsLayoutModalOpen] = useState(false)
  const initializedSpace = useRef<string | null>(null)
  const [isInitializing, setIsInitializing] = useState(false)
  useEffect(() => {
    setIsInitializing(false)
    setSample(undefined)
    setModifiedSectionTypes(new Set())
    setDiscardSavedDraft(false)
    setLayoutModalData(null)
    setIsLayoutModalOpen(false)
    setError('')
  }, [spaceId])
  const livePreview = useQuery({
    queryKey: ['yullo', 'appearance-live-preview', spaceId],
    queryFn: () => appearanceApi.getLivePreview(spaceId),
    enabled: Boolean(spaceId),
  })
  const [exampleVisibility, setExampleVisibility] = useState<Partial<Record<PreviewSectionType, boolean>>>({})
  useEffect(() => setExampleVisibility({}), [spaceId])
  const [buildingSection, setBuildingSection] = useState<PreviewSectionType | undefined>()

  const previewContent = useMemo(() => {
    if (!query.data) return undefined
    const fixture = createAppearancePreviewFixtures(query.data.space.purpose as SpacePurpose, spaceSummary)
    // The preview starts with actual live content. Examples are opt-in below;
    // filling missing live sections with fixtures misrepresents the public page.
    const base = livePreview.data || { schemaVersion: 1 as const, sections: [] }
    const withSavedDraft = mergeAppearancePreview(base, discardSavedDraft ? null : query.data.editorDraft?.previewContent || null)
    const withDraft = mergeAppearancePreview(withSavedDraft, previewState.content)
    const sections = withDraft.sections.filter((section) =>
      exampleVisibility[section.type] !== false || section.items.some((item) => item.source === 'grounded'),
    )
    for (const type of Object.keys(exampleVisibility) as PreviewSectionType[]) {
      if (!exampleVisibility[type]) continue
      const example = fixture.sections.find((section) => section.type === type)
      if (!example) continue
      const index = sections.findIndex((section) => section.type === type)
      if (index >= 0) sections[index] = example
      else sections.push(example)
    }
    return {
      ...withDraft,
      sections,
    }
  }, [query.data, spaceSummary, livePreview.data, previewState.content, exampleVisibility, discardSavedDraft])
  const exampleSections = previewContent?.sections
    .filter((section) => section.items.some((item) => item.source === 'example'))
    .map((section) => section.type) || []

  const [activeModalSection, setActiveModalSection] = useState<PreviewSectionType | null>(null)

  const applySection = useMutation({
    mutationFn: (targetSection?: any) => {
      const section = targetSection || (activeModalSection
        ? previewState.content?.sections.find((s) => s.type === activeModalSection)
        : previewState.content?.sections[0])
      if (!section) throw new Error('No generated section to apply')
      return appearanceApi.applyPreviewSection(spaceId, section)
    },
    onSuccess: async (content, targetSection) => {
      queryClient.setQueryData(['yullo', 'appearance-live-preview', spaceId], content)
      const sectionType = targetSection?.type || activeModalSection
      if (sectionType) {
        clearSectionDraft(sectionType)
      } else {
        clearPreview()
      }
      setActiveModalSection(null)
      setError('')
      try {
        const updated = await appearanceApi.get(spaceId)
        // Applying content advances the revision without replacing layout edits.
        loadedRevision.current = updated.revision
        queryClient.setQueryData(['yullo', 'appearance', spaceId], updated)
      } catch {
        setError('Section applied. Refresh before saving appearance changes.')
      }
    },
    onError: (reason: any) => setError(reason?.response?.data?.detail || 'Could not apply this section.'),
  })

  const handlePullSectionData = useCallback((type: PreviewSectionType) => {
    if (!history.draft.sections.some((section) => section.type === type && section.visible)) return
    setExampleVisibility((current) => {
      const next = { ...current }
      delete next[type]
      return next
    })
    setBuildingSection(type)
    void generatePreview(false, type, previewContent)
      .then(() => {
        setActiveModalSection(type)
      })
      .finally(() => setBuildingSection(undefined))
  }, [history.draft.sections, generatePreview, previewContent])

  const handleReviewDraft = useCallback((type: PreviewSectionType) => {
    setActiveModalSection(type)
  }, [])

  const handleConfirmSectionData = useCallback(() => {
    applySection.mutate(undefined, {
      onSuccess: () => {
        setActiveModalSection(null)
      },
    })
  }, [applySection])

  const handleCancelSectionData = useCallback(() => {
    if (activeModalSection) {
      clearSectionDraft(activeModalSection)
    }
    setActiveModalSection(null)
  }, [activeModalSection, clearSectionDraft])

  const keepSection = useCallback((type: PreviewSectionType) => {
    if (!history.draft.keepSections?.includes(type)) {
      history.apply({ ...history.draft, keepSections: [...(history.draft.keepSections || []), type] })
    }
  }, [history])

  const handleCardAction = (type: PreviewSectionType, key: string, action: -1 | 1 | 'remove') => {
    const section = previewContent?.sections.find(s => s.type === type)
    if (!section) return
    const items = [...section.items]
    const index = items.findIndex(item => item.key === key)
    if (index < 0) return
    let galleryVideoIds = section.galleryVideoIds
    if (action === 'remove') {
      if (items.length === 1) return
      const [removed] = items.splice(index, 1)
      const film = query.data?.space.galleryVideos?.find(video => video.poster && video.poster === removed.imageUrl)
      if (film && galleryVideoIds) galleryVideoIds = galleryVideoIds.filter(id => id !== film.id)
    } else {
      const target = index + action
      if (target < 0 || target >= items.length) return
      ;[items[index], items[target]] = [items[target], items[index]]
    }
    const sections = (previewState.content?.sections || []).filter(s => s.type !== type)
    setPreviewContent({ schemaVersion: 1, sections: [...sections, { ...section, items, galleryVideoIds }] })
    keepSection(type)
    setModifiedSectionTypes(prev => new Set(prev).add(type))
  }

  const handleUploadItemImage = useCallback(
    async (sectionType: PreviewSectionType, itemKey: string, file: File, review = false) => {
      try {
        const asset = await appearanceApi.uploadAsset(spaceId, file)
        if (asset?.url) {
          const currentSection = previewContent?.sections.find((s) => s.type === sectionType)
          if (!review) keepSection(sectionType)
          updateItemImage(sectionType, itemKey, asset.url, asset.id, currentSection)
          if (!review) setModifiedSectionTypes((prev) => new Set(prev).add(sectionType))
          queryClient.invalidateQueries({ queryKey: ['yullo', 'appearance', spaceId] })
        }
      } catch {
        throw new Error('Could not upload this image. Please try again.')
      }
    },
    [spaceId, updateItemImage, queryClient, previewContent, keepSection],
  )

  const handleUpdateSectionHeading = useCallback(
    (sectionType: PreviewSectionType, newHeading: string) => {
      const currentSection = previewContent?.sections.find((s) => s.type === sectionType)
      keepSection(sectionType)
      updateSectionHeading(sectionType, newHeading, currentSection)
      setModifiedSectionTypes((prev) => new Set(prev).add(sectionType))
    },
    [previewContent, keepSection, updateSectionHeading],
  )

  const handleUpdateSectionItem = useCallback(
    (
      sectionType: PreviewSectionType,
      itemKey: string,
      updates: Partial<Pick<AppearancePreviewItem, 'title' | 'description' | 'meta'>>,
    ) => {
      const currentSection = previewContent?.sections.find((s) => s.type === sectionType)
      keepSection(sectionType)
      updateSectionItem(sectionType, itemKey, updates, currentSection)
      setModifiedSectionTypes((prev) => new Set(prev).add(sectionType))
    },
    [previewContent, keepSection, updateSectionItem],
  )

  const modalSectionData = useMemo(() => {
    if (!activeModalSection) return null
    return previewState.content?.sections.find((s) => s.type === activeModalSection) || null
  }, [activeModalSection, previewState.content])

  const modalSectionLabel = useMemo(() => {
    if (!activeModalSection) return ''
    return activeModalSection === 'portfolio' ? 'Selected work' : activeModalSection.replace(/_/g, ' ')
  }, [activeModalSection])

  const { draft, replace } = history
  useEffect(() => {
    if (query.data && (loadedSpace.current !== spaceId || loadedRevision.current !== query.data.revision)) {
      const next = resolvePresentationConfig(query.data.effectiveConfig)
      // A slow initialization/refetch must not overwrite edits made while it ran.
      if (loadedSpace.current !== spaceId || JSON.stringify(draft) === loadedConfig.current) {
        replace(next)
      }
      loadedSpace.current = spaceId
      loadedConfig.current = JSON.stringify(next)
      loadedRevision.current = query.data.revision
    }
  }, [spaceId, query.data, draft, replace])

  const handleRebuildLayout = useCallback(async (force = true) => {
    setLayoutModalData(null)
    setIsRebuildingLayout(true)
    setIsLayoutModalOpen(true)
    setError('')
    try {
      const result = await appearanceApi.rebuildLayout(spaceId, force, history.draft)
      if (currentSpace.current === spaceId) setLayoutModalData(result)
    } catch (err: any) {
      if (currentSpace.current === spaceId) setError(err?.response?.data?.detail || 'Could not rebuild layout.')
    } finally {
      if (currentSpace.current === spaceId) setIsRebuildingLayout(false)
    }
  }, [spaceId, history.draft])

  const handleConfirmRebuiltLayout = useCallback(() => {
    if (!layoutModalData) return
    setDiscardSavedDraft(Boolean(query.data?.editorDraft))
    history.apply({ ...layoutModalData.config, customSections: history.draft.customSections })
    if (layoutModalData.previewContent) {
      const kept = (previewContent?.sections || []).filter(section =>
        layoutModalData.config.keepSections?.includes(section.type) && section.items.every(item => item.source === 'grounded'))
      setPreviewContent({ ...layoutModalData.previewContent, sections: [...layoutModalData.previewContent.sections, ...kept] }, layoutModalData.explanation)
      setModifiedSectionTypes(
        (prev) => new Set([...prev, ...layoutModalData.previewContent.sections.map((s) => s.type), ...kept.filter(s => query.data?.editorDraft?.previewContent.sections.some(d => d.type === s.type)).map(s => s.type)]),
      )
    }
    setIsLayoutModalOpen(false)
    setLayoutModalData(null)
  }, [layoutModalData, history, previewContent, setPreviewContent, query.data?.editorDraft])

  const handleCancelRebuiltLayout = useCallback(() => {
    setIsLayoutModalOpen(false)
    setLayoutModalData(null)
  }, [])

  useEffect(() => {
    if (
      query.data &&
      !query.data.appearanceInitialized && !query.data.unreadableLinks && !query.data.waitingForKnowledge &&
      initializedSpace.current !== spaceId &&
      query.data.publishedConfig.presentationSource === 'default'
    ) {
      initializedSpace.current = spaceId
      setIsInitializing(true)
      void appearanceApi.initialize(spaceId)
        .then(async result => {
          if (result.appearanceInitialized && !result.editorDraft) {
            await queryClient.invalidateQueries({ queryKey: ['yullo', 'appearance-live-preview', spaceId] })
          }
          void queryClient.invalidateQueries({ queryKey: ['identity', spaceId] })
          if (result.waitingForKnowledge && currentSpace.current === spaceId) initializedSpace.current = null
          queryClient.setQueryData(['yullo', 'appearance', spaceId], result)
        })
        .catch(() => {
          if (currentSpace.current === spaceId) setError('Could not prepare your appearance. Try Rebuild layout.')
        })
        .finally(() => {
          if (currentSpace.current === spaceId) setIsInitializing(false)
        })
    }
  }, [spaceId, query.data, queryClient])

  const dirty = useMemo(() => {
    const configDirty = Boolean(query.data) && JSON.stringify(history.draft) !== JSON.stringify(resolvePresentationConfig(query.data?.publishedConfig))
    return configDirty || modifiedSectionTypes.size > 0 || discardSavedDraft || Boolean(query.data?.editorDraft?.previewContent.sections.length)
  }, [history.draft, query.data, modifiedSectionTypes, discardSavedDraft])
  const unsavedEdits = Boolean(query.data) && (
    JSON.stringify(history.draft) !== JSON.stringify(resolvePresentationConfig(query.data!.effectiveConfig))
    || modifiedSectionTypes.size > 0 || discardSavedDraft
  )
  const confirmLeave = useUnsavedChangesGuard(unsavedEdits)

  useEffect(() => {
    const media = window.matchMedia('(max-width: 899px)')
    const syncLayout = () => setIsCompactLayout(media.matches)
    syncLayout()
    media.addEventListener('change', syncLayout)
    return () => media.removeEventListener('change', syncLayout)
  }, [])
  const save = useMutation({
    mutationFn: async () => {
      let result = query.data!
      const configDirty = JSON.stringify(history.draft) !== JSON.stringify(resolvePresentationConfig(query.data?.publishedConfig))
      if (configDirty || discardSavedDraft) {
        result = await appearanceApi.save(spaceId, history.draft, loadedRevision.current ?? query.data!.revision, discardSavedDraft)
      }
      const pendingTypes = new Set([
        ...(!discardSavedDraft ? query.data?.editorDraft?.previewContent.sections.map((section) => section.type) || [] : []),
        ...modifiedSectionTypes,
      ])
      if (pendingTypes.size > 0) {
        for (const type of pendingTypes) {
          const section =
            previewState.content?.sections.find((s) => s.type === type) ||
            previewContent?.sections.find((s) => s.type === type)
          if (section) {
            const updatedContent = await appearanceApi.applyPreviewSection(spaceId, section)
            queryClient.setQueryData(['yullo', 'appearance-live-preview', spaceId], updatedContent)
          }
        }
        result = await appearanceApi.get(spaceId)
      }
      return result
    },
    onSuccess: (result) => {
      queryClient.setQueryData(['yullo', 'appearance', spaceId], result)
      queryClient.invalidateQueries({ queryKey: ['identity', spaceId] })
      history.replace(resolvePresentationConfig(result.effectiveConfig))
      loadedConfig.current = JSON.stringify(resolvePresentationConfig(result.effectiveConfig))
      loadedRevision.current = result.revision
      setModifiedSectionTypes(new Set())
      setDiscardSavedDraft(false)
      clearPreview()
      setError('')
      setSaved(true)
      window.setTimeout(() => setSaved(false), 900)
    },
    onError: (reason: any) =>
      setError(
        reason?.response?.data?.detail?.message ||
          (typeof reason?.response?.data?.detail === 'string' && reason.response.data.detail) ||
          'Could not save appearance. Your draft is unchanged.',
      ),
  })

  const applyAura = (candidate: AppearanceCandidate) =>
    history.apply({ ...candidate.config, customSections: history.draft.customSections })

  const toggleLive = useMutation({
    mutationFn: () => formsApi.toggleLive(spaceId, query.data?.space.status !== 'live'),
    onSuccess: (identity) => {
      queryClient.setQueryData<AppearanceResponse>(['yullo', 'appearance', spaceId], (current) => current ? { ...current, space: { ...current.space, status: identity.status || current.space.status } } : current)
      queryClient.setQueryData(['identity', spaceId], identity)
      for (const key of ['yullo-space-hierarchy', 'yullo-home', 'yullo-public-directory']) {
        void queryClient.invalidateQueries({ queryKey: [key] })
      }
      setError('')
    },
    onError: (reason: any) => setError(reason.response?.status === 409 && typeof reason.response.data?.detail === 'string' ? reason.response.data.detail : 'Could not change public link visibility.'),
  })

  const upload = useMutation({
    mutationFn: async (request: File[] | { sectionFiles: File[] }) => {
      if (Array.isArray(request)) return Promise.all(request.map(file => appearanceApi.uploadAsset(spaceId, file)))
      // Upload in order so each file sees the updated Space quota.
      const uploaded: AppearanceAsset[] = []
      for (const file of request.sectionFiles) {
        try {
          uploaded.push(await appearanceApi.uploadAsset(spaceId, file))
        } catch {
          // The section editor reports partial success and keeps the other photos.
          continue
        }
      }
      return uploaded
    },
    onSuccess: (assets, request) => {
      queryClient.setQueryData<AppearanceResponse>(['yullo', 'appearance', spaceId], (current) => current ? { ...current, assets: [...assets, ...current.assets] } : current)
      if (!Array.isArray(request)) return
      if (assets[0]) history.apply({ ...history.draft, keepDesign: true, hero: { ...history.draft.hero, assetId: assets[0].id, visible: true } })
      setAssetError('')
      setAssetNotice('Image uploaded. Save appearance to publish its placement.')
    },
    onError: (reason: any) => setAssetError(reason?.response?.data?.detail || 'Could not add this image.'),
  })

  const removeAsset = useMutation({
    mutationFn: (asset: AppearanceAsset) => appearanceApi.removeAsset(spaceId, asset.id).then(() => asset),
    onSuccess: (asset) => {
      queryClient.setQueryData<AppearanceResponse>(['yullo', 'appearance', spaceId], (current) => current ? { ...current, assets: current.assets.filter((item) => item.id !== asset.id) } : current)
      if (history.draft.hero.assetId === asset.id) history.apply({ ...history.draft, keepDesign: true, hero: { ...history.draft.hero, assetId: null, visible: false }, backgroundTreatment: history.draft.backgroundTreatment === 'image' ? 'soft' : history.draft.backgroundTreatment })
      setAssetError('')
      setAssetNotice('Image deleted.')
    },
    onError: (reason: any) => setAssetError(reason?.response?.data?.detail || 'Could not remove this image.'),
  })

  const updateAsset = useMutation({
    mutationFn: ({ asset, altText }: { asset: AppearanceAsset; altText: string }) => appearanceApi.updateAsset(spaceId, asset.id, altText.trim() || null),
    onSuccess: (asset) => {
      queryClient.setQueryData<AppearanceResponse>(['yullo', 'appearance', spaceId], (current) => current ? { ...current, assets: current.assets.map((item) => item.id === asset.id ? asset : item) } : current)
      setAssetError('')
    },
    onError: (reason: any) => setAssetError(reason?.response?.data?.detail || 'Could not update the image description.'),
  })

  const handleSelectModalAsset = useCallback(
    (asset: AppearanceAsset) => {
      if (!imagePickerTarget) return
      if (imagePickerTarget.itemKey === 'hero') {
        history.apply({
          ...history.draft, keepDesign: true,
          hero: {
            ...history.draft.hero,
            assetId: asset.id,
            visible: true,
            layout: !query.data?.space.isSubspace && history.draft.chatStyle !== 'profile' && history.draft.chatStyle !== 'profile2' && history.draft.hero.layout === 'centered'
              ? 'image_right' : history.draft.hero.layout,
          },
          backgroundTreatment: history.draft.backgroundTreatment === 'image' ? 'image' : history.draft.backgroundTreatment,
        })
      } else {
        const currentSection = previewContent?.sections.find((s) => s.type === imagePickerTarget.sectionType)
        if (!imagePickerTarget.review) keepSection(imagePickerTarget.sectionType)
        updateItemImage(imagePickerTarget.sectionType, imagePickerTarget.itemKey, asset.url, asset.id, currentSection)
        if (!imagePickerTarget.review) setModifiedSectionTypes((prev) => new Set(prev).add(imagePickerTarget.sectionType))
      }
      setImagePickerTarget(null)
    },
    [imagePickerTarget, history, keepSection, updateItemImage, previewContent, query.data?.space.isSubspace],
  )

  const handleUploadModalFile = useCallback(
    async (file: File) => {
      if (!imagePickerTarget) return
      if (imagePickerTarget.itemKey === 'hero') {
        try {
          await upload.mutateAsync([file])
        } catch {
          throw new Error('Could not upload this image. Please try again.')
        }
      } else {
        await handleUploadItemImage(imagePickerTarget.sectionType, imagePickerTarget.itemKey, file, imagePickerTarget.review)
      }
      setImagePickerTarget(null)
    },
    [imagePickerTarget, upload, handleUploadItemImage],
  )

  const handleRemoveModalImage = useCallback(() => {
    if (!imagePickerTarget) return
    if (imagePickerTarget.itemKey === 'hero') {
      history.apply({
        ...history.draft, keepDesign: true,
        hero: { ...history.draft.hero, assetId: null, visible: false },
        backgroundTreatment: history.draft.backgroundTreatment === 'image' ? 'soft' : history.draft.backgroundTreatment,
      })
    } else {
      const currentSection = previewContent?.sections.find((s) => s.type === imagePickerTarget.sectionType)
      if (!imagePickerTarget.review) keepSection(imagePickerTarget.sectionType)
      updateItemImage(imagePickerTarget.sectionType, imagePickerTarget.itemKey, '', undefined, currentSection)
      if (!imagePickerTarget.review) setModifiedSectionTypes((prev) => new Set(prev).add(imagePickerTarget.sectionType))
    }
    setImagePickerTarget(null)
  }, [imagePickerTarget, history, keepSection, updateItemImage, previewContent])

  if (query.isLoading) return <div className="yullo-app min-h-screen bg-[var(--canvas)]"><YulloAppHeader spaceId={spaceId} /><div className="p-8 text-sm text-[var(--text-secondary)]">Loading appearance…</div></div>
  if (query.isError || !query.data) return <div className="yullo-app min-h-screen bg-[var(--canvas)]"><YulloAppHeader spaceId={spaceId} /><div className="p-8"><p>Could not load appearance.</p><button className="mt-4 underline" onClick={() => navigate(-1)}>Go back</button></div></div>

  const readerFiles = readerSelection(query.data.space.readerResources || [], history.draft.reader).selected
    .filter(file => typeof file.public_resource === 'boolean')
  const hiddenFiles = readerFiles.filter(file => !file.public_resource)

  const previewSection = (target: PreviewTarget, example = false) => {
    setSample(example ? target : undefined)
    switchMode('preview')
    if (example) return
    requestAnimationFrame(() => {
      const frame = stage.current?.querySelector('iframe')
      const section = frame?.contentDocument?.querySelector(`section[aria-label="${target}"]`)
      section?.scrollIntoView({ block: 'center' })
    })
  }

  const inactive = (mode: MobileMode) => (
    isCompactLayout && mobileMode !== mode ? { inert: '' } : {}
  ) as any

  const locateSection = (id: string, open: boolean, cover = false) => {
    setSample(undefined)
    if (open) switchMode('preview')
    if (!open && isCompactLayout) return
    requestAnimationFrame(() => {
      const frame = stage.current?.querySelector('iframe')
      const target = frame?.contentDocument?.querySelector<HTMLElement>(cover ? '.yp-deck' : `[data-custom-section="${id}"]`)
      if (!target || !frame) return
      if (cover) target.dispatchEvent(new CustomEvent('preview-question', { detail: id }))
      // Scroll only the public page, never the surrounding editor.
      const viewport = target.closest<HTMLElement>('.overflow-y-auto')
      if (viewport) viewport.scrollTop += target.getBoundingClientRect().top - viewport.getBoundingClientRect().top - 16
    })
  }

  const handleRemoveAsset = (asset: AppearanceAsset) => {
    if (history.draft.customSections?.some(row => row.items.some(item => item.type === 'image' && item.assetId === asset.id))) {
      setAssetError('Remove this image from your custom sections before deleting it.')
      return
    }
    if (history.draft.hero.assetId === asset.id) {
      history.apply({ ...history.draft, keepDesign: true, hero: { ...history.draft.hero, assetId: null, visible: false }, backgroundTreatment: history.draft.backgroundTreatment === 'image' ? 'soft' : history.draft.backgroundTreatment })
      setAssetNotice('Removed from this draft. Save appearance before deleting the image.')
      return
    }
    if (query.data.publishedConfig.hero.assetId === asset.id) {
      setAssetError('Save the new appearance before deleting this image.')
      return
    }
    if (window.confirm(`Delete ${asset.filename}?`)) removeAsset.mutate(asset)
  }

  return (
    <div data-studio={studio || undefined} className="yullo-app appearance-page min-h-screen bg-[var(--canvas)] text-[var(--text-primary)]">
      <YulloAppHeader spaceId={spaceId} />
      <AppearanceHeader
        space={query.data.space}
        dirty={dirty}
        draftSaved={Boolean(query.data.editorDraft) && !unsavedEdits}
        canUndo={history.canUndo}
        canRedo={history.canRedo}
        saving={save.isPending || upload.isPending || isInitializing}
        saved={saved}
        togglingLive={toggleLive.isPending}
        onBack={() => confirmLeave() && navigate(`/yullo/spaces/${spaceId}`)}
        onToggleLive={() => toggleLive.mutate()}
        onUndo={history.undo}
        onRedo={history.redo}
        onReset={() => {
          history.replace(resolvePresentationConfig(query.data.publishedConfig))
          clearPreview()
          setModifiedSectionTypes(new Set())
          setDiscardSavedDraft(Boolean(query.data.editorDraft))
        }}
        onSave={() => save.mutate()}
      />
      {query.data.editorDraft && query.data.space.status !== 'live' && !isInitializing && (
        <p role="status" className="mx-4 my-2 text-sm">Review this draft and save it before going live. Only supported content can be included.</p>
      )}
      {dirty && query.data.space.status === 'live' && (!studio || !isCompactLayout) && (
        <section aria-label="Unpublished changes" className="mx-4 my-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border)] border-l-4 border-l-[var(--accent)] bg-[var(--surface-soft)] px-4 py-3 text-sm">
          <div className="min-w-0 flex-1 basis-52">
            <p className="font-semibold">This design hasn’t been published yet</p>
            <p className="text-[var(--text-secondary)]">Your link is live. Visitors still see the last published version.</p>
          </div>
          <button type="button" className="rounded-lg bg-[var(--accent-solid)] px-4 py-2.5 font-medium text-[var(--accent-on-solid)] disabled:opacity-50"
            disabled={save.isPending || upload.isPending || toggleLive.isPending || isInitializing} onClick={() => save.mutate()}>
            {save.isPending ? 'Publishing…' : 'Publish changes'}
          </button>
        </section>
      )}
      {hiddenFiles.length > 0 && (
        <section aria-label="Preview file visibility" className="mx-4 my-2 rounded-lg border border-[var(--border)] border-l-[3px] border-l-[var(--accent)] bg-[var(--surface-soft)] px-4 py-3 text-sm">
          <p className="font-semibold">Your preview includes files visitors can’t see yet</p>
          <p className="mt-1 text-[var(--text-secondary)]">
            These files are active in your appearance, but their pages are hidden on your live Space. Check the box to show each file to visitors.
          </p>
          <ul className="max-h-64 overflow-y-auto">
            {hiddenFiles.map(file => <li key={file.id} className="mt-3 border-t border-[var(--border)] pt-2">
              <strong>{resourceTitle(file.title)}</strong>
              <PublicResourceToggle spaceId={spaceId} source={file} onSaved={() => { void query.refetch() }} />
            </li>)}
          </ul>
        </section>
      )}
      {error && <div className="appearance-error" role="alert">{error}</div>}
      {query.data.unreadableLinks && <div role="status" className="px-4 py-2">
        Aura couldn’t read your source links. Retry in Knowledge or upload a copy to include their content in your preview.{' '}
        <button className="underline" onClick={() => confirmLeave() && navigate(`/yullo/spaces/${spaceId}/aura-knowledge`)}>Open Knowledge</button>
      </div>}
      {query.data.waitingForKnowledge && <p role="status" className="px-4 py-2">Reading your sources. Your first preview will build automatically when they’re ready.</p>}
      <MobileModeSwitcher value={mobileMode} onChange={switchMode} />
      <main className="appearance-shell">
        <div ref={stage} className={`appearance-mode appearance-preview-mode ${mobileMode === 'preview' ? 'is-active' : ''}`} aria-hidden={isCompactLayout && mobileMode !== 'preview'} {...inactive('preview')}>
          <SectionEditorContext.Provider value={{
            editProfile: studio ? config => history.apply({ ...config, presentationSource: 'owner' }) : undefined,
            tableSelection,
            sectionExamples: studio ? sectionExamples : undefined,
            bookingPreview: query.data.space.previewBookingLinks,
            pageDetailsPreview: query.data.space.previewPageDetails,
            generating: previewState.isGenerating || isInitializing,
            toggle: (type) => history.apply({ ...history.draft, keepDesign: true, sections: history.draft.sections.map((section) => section.type === type ? { ...section, visible: !section.visible } : section) }),
            build: handlePullSectionData,
            uploadItemImage: handleUploadItemImage,
            openImagePicker: (target) => setImagePickerTarget(target),
            updateSectionHeading: handleUpdateSectionHeading,
            updateSectionItem: handleUpdateSectionItem,
          }}>
            {/* Keep zoom and scroll when draft content changes. */}
            <AppearanceCanvas studio={studio} sample={sample} closeSample={() => setSample(undefined)} key={spaceId} space={query.data.space} config={history.draft} assets={query.data.assets} device={device} onDeviceChange={setDevice} previewContent={previewContent} isGenerating={previewState.isGenerating || isInitializing || isRebuildingLayout} />
          </SectionEditorContext.Provider>
        </div>
        <div onFocusCapture={studio && isCompactLayout ? event => { lastTool.current = event.target } : undefined}
          className={`appearance-mode appearance-customize-mode ${mobileMode === 'customize' ? 'is-active' : ''}`} aria-hidden={isCompactLayout && mobileMode !== 'customize'} {...inactive('customize')}>
          <AppearanceInspector key={spaceId} onPreview={previewSection} studioSpace={studio ? query.data.space : undefined} readerResources={query.data.space.readerResources} films={query.data.space.galleryVideos}
            spaceId={spaceId} 
            coverUrl={query.data.space.logoUrl}
            isSubspace={query.data.space.isSubspace}
            purpose={query.data.space.purpose as SpacePurpose} 
            config={history.draft} 
            assets={query.data.assets} 
            assetUploading={upload.isPending} 
            assetError={assetError} 
            assetNotice={assetNotice}
            previewStatus={previewState.status === 'idle' && query.data.editorDraft ? 'ready' : previewState.status}
            previewGenerating={previewState.isGenerating || isRebuildingLayout || isInitializing}
            previewGroundedCount={(previewState.content || (!discardSavedDraft ? query.data.editorDraft?.previewContent : null))?.sections.reduce((acc, section) => acc + section.items.filter((item) => item.source === 'grounded').length, 0) || 0}
            previewLastUpdate={previewState.lastUpdate}
            previewExplanation={previewState.explanation || query.data.editorDraft?.explanation}
            previewContent={previewContent}
            onPreviewRebuild={() => void handleRebuildLayout(true)}
            previewDraftTypes={previewState.content?.sections.map((s) => s.type) || (buildingSection ? [buildingSection] : [])}
            previewApplying={applySection.isPending}
            exampleSections={exampleSections}
            onToggleExample={(type) => setExampleVisibility((current) => ({ ...current, [type]: !exampleSections.includes(type) }))}
            onBuildSection={handlePullSectionData}
            onApplySection={(type) => {
              const target = previewState.content?.sections.find((s) => s.type === type)
              if (target) applySection.mutate(target)
            }}
            onDiscardSection={(type) => {
              if (type) clearSectionDraft(type)
              else clearPreview()
            }}
            onReviewDraftSection={handleReviewDraft}
            onCardAction={handleCardAction}
            onChange={config => history.apply({ ...config, presentationSource: 'owner' })}
            onAuraApply={applyAura} 
            onUpload={(files) => upload.mutate(files)}
            onLocate={locateSection}
            onTableSelection={setTableSelection}
            onSectionUpload={files => upload.mutateAsync({ sectionFiles: files })}
            onRemoveAsset={handleRemoveAsset}
            onAssetAltText={(asset, altText) => updateAsset.mutate({ asset, altText })} 
            onOpenAssetPicker={() => {
              if (history.draft.chatStyle === 'profile' || history.draft.chatStyle === 'profile2') setSample(undefined)
              setImagePickerTarget({
                sectionType: 'hero' as any,
                itemKey: 'hero',
                itemTitle: 'Opening image',
                currentImageUrl: query.data.assets.find((a) => a.id === history.draft.hero.assetId)?.url,
              })
            }}
          />
        </div>
      </main>
      <div className="appearance-mobile-savebar">
        {studio && <div className="studio-mobile-history">
          <button type="button" aria-label="Undo appearance change" disabled={!history.canUndo} onClick={history.undo}><Undo2 size={18} /></button>
          <button type="button" aria-label="Redo appearance change" disabled={!history.canRedo} onClick={history.redo}><Redo2 size={18} /></button>
        </div>}
        <span role="status">{dirty ? query.data.space.status === 'live' ? 'Changes not live' : 'Save before sharing' : query.data.space.status === 'live' ? 'Live' : 'Private'}</span>
        <button className="shrink-0 rounded-lg bg-[var(--accent-solid)] px-4 py-2 text-sm font-medium text-[var(--accent-on-solid)] disabled:opacity-50" onClick={() => save.mutate()} disabled={!dirty || toggleLive.isPending || save.isPending || upload.isPending || isInitializing}>{save.isPending ? 'Saving…' : query.data.space.status === 'live' && dirty ? 'Publish' : 'Save'}</button>
      </div>
      <SectionDataModal
        isOpen={Boolean(activeModalSection)}
        sectionType={activeModalSection}
        sectionLabel={modalSectionLabel}
        isLoading={previewState.isGenerating || buildingSection === activeModalSection}
        isApplying={applySection.isPending}
        sectionData={modalSectionData}
        assets={query.data.assets}
        explanation={previewState.explanation}
        status={previewState.status}
        onConfirm={handleConfirmSectionData}
        onCancel={handleCancelSectionData}
        onChooseImage={(item) => {
          if (activeModalSection) setImagePickerTarget({ sectionType: activeModalSection, itemKey: item.key, itemTitle: item.title, currentImageUrl: item.imageUrl, review: true })
        }}
        onRemoveImage={(item) => {
          if (activeModalSection) updateItemImage(activeModalSection, item.key, '', undefined, modalSectionData || undefined)
        }}
      />
      <LayoutConfirmModal
        isOpen={isLayoutModalOpen}
        isLoading={isRebuildingLayout}
        config={layoutModalData?.config}
        previewContent={layoutModalData?.previewContent}
        explanation={layoutModalData?.explanation || error}
        status={isRebuildingLayout ? 'idle' : layoutModalData ? 'ready' : 'unavailable'}
        onConfirm={handleConfirmRebuiltLayout}
        onCancel={handleCancelRebuiltLayout}
      />
      <AssetPickerModal
        isOpen={Boolean(imagePickerTarget)}
        target={imagePickerTarget}
        assets={query.data?.assets || []}
        isUploading={upload.isPending}
        onClose={() => setImagePickerTarget(null)}
        onSelectAsset={handleSelectModalAsset}
        onUploadFile={handleUploadModalFile}
        onRemoveImage={handleRemoveModalImage}
      />
    </div>
  )
}
