import { useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUpRight, Check, Clapperboard, MapPin, Play, Plus, X } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { hierarchyKey, useSpaceHierarchy } from '../../../api/spaces'
import { appearanceApi } from '../../../api/appearance'
import { formsApi, type IdentityFormResponse, type IdentityFormUpdate } from '../../../api/forms'
import { useYulloAppStore } from '../../../store/useYulloAppStore'
import type { PublicSpace } from '../../../services/aura/types'
import { useSectionEditor } from '../../appearance/preview/SectionEditorContext'
import { maxCustomSections, type CustomSection, type SpacePresentationConfig } from '../../appearance/presentation/schema'
import { reelUrl } from '../../appearance/presentation/profileReel'
import { ProfileEditing, RefreshPublicProfile, type EditTarget } from './profileEditing'
import { linkInfo } from './profileLinkInfo'
import './profile-editor.css'

type Props = { space: PublicSpace; poster?: string; activeId?: string; select: (id: string) => void }
type Change = { config: SpacePresentationConfig; focus?: string } | { identity: Omit<IdentityFormUpdate, 'expected_revision'> }
type FormProps = Props & { target: EditTarget; save: (change: Change) => void; busy: boolean; live: boolean }

export function ProfileQuickEdit({ children, ...props }: Props & { children: ReactNode }) {
  const studio = useSectionEditor()
  const owner = useYulloAppStore(s => s.user?.id)
  const spaces = useSpaceHierarchy()
  const [request, setRequest] = useState<{ target: EditTarget; owner?: string }>()
  const live = !props.space.ownerPreview
  const allowed = live ? !!owner && spaces.data?.some(row => row.active && row.id === props.space.id) : !!studio?.editProfile
  return <ProfileEditing.Provider value={allowed ? { live, open: target => setRequest({ target, owner }) } : null}>
    {children}
    {allowed && request && request.owner === owner && <Editor {...props} target={request.target}
      owner={owner} live={live} close={() => setRequest(undefined)} />}
  </ProfileEditing.Provider>
}

function Editor({ close, owner, live, ...props }: Props & { target: EditTarget; live: boolean; close: () => void; owner?: string }) {
  const { space, target, select } = props
  const dialog = useRef<HTMLDialogElement>(null)
  const apply = useSectionEditor()?.editProfile
  const refresh = useContext(RefreshPublicProfile)
  const cache = useQueryClient()
  const [state, setState] = useState<{ revision: number; config?: SpacePresentationConfig; identity?: IdentityFormResponse } | undefined>(
    live ? undefined : { revision: 0, config: space.presentationConfig ?? undefined })
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const id = space.id!
  const identity = target.mode === 'identity' || target.mode === 'links'
  useEffect(() => {
    dialog.current?.showModal()
    if (!live) return
    let cancelled = false
    async function load() {
      try {
        if (identity) {
          const data = await formsApi.getIdentity(id, owner)
          if (cancelled || owner !== useYulloAppStore.getState().user?.id) return
          if (data.space_id !== id || data.slug !== space.handle || data.parent_space_id) throw new Error()
          if (target.mode === 'links' && !data.profile_link_labels) {
            setError('Link editing is unavailable. Refresh the profile and try again.')
            return
          }
          setState({ revision: data.revision, identity: data })
        } else {
          // Save the full authorized config only. Public sections may be filtered.
          const data = await appearanceApi.get(id)
          if (cancelled || owner !== useYulloAppStore.getState().user?.id) return
          if (data.editorDraft || data.space.status !== 'live' || data.space.id !== id || data.effectiveConfig.chatStyle !== 'profile2') {
            setError('Open Appearance to review your latest changes.')
          } else if (target.sectionId && !data.effectiveConfig.customSections?.some(row => row.visible && row.id === target.sectionId)) {
            setError('This section changed. Refresh the profile and try again.')
          } else setState({ revision: data.revision, config: data.effectiveConfig })
        }
      } catch { if (!cancelled) setError('Couldn’t load this profile. Close and try again.') }
    }
    void load()
    return () => { cancelled = true }
  }, [id, owner, live, identity, space.handle, target.sectionId, target.mode])

  async function save(change: Change) {
    if (!state || busy || saved) return
    if (!live) {
      if ('config' in change && apply) {
        apply(change.config)
        if (change.focus) select(change.focus)
        dialog.current?.close()
      }
      return
    }
    if (!owner || owner !== useYulloAppStore.getState().user?.id) return
    setBusy(true)
    setError('')
    try {
      if ('config' in change) await appearanceApi.save(id, change.config, state.revision)
      else await formsApi.updateIdentity(id, { ...change.identity, generate_missing_category: false, expected_revision: state.revision }, owner)
      if (owner !== useYulloAppStore.getState().user?.id) return
      for (const queryKey of [['yullo', 'appearance', id], ['identity', id], hierarchyKey(owner), ['yullo-home'], ['yullo-public-directory']]) {
        void cache.invalidateQueries({ queryKey })
      }
      setSaved(true)
    } catch {
      setError('Couldn’t save. Check your entries or reopen the editor for the latest version.')
      setBusy(false)
      return
    }
    try {
      if (!refresh) return
      await refresh(space)
      if ('config' in change && change.focus) select(change.focus)
      dialog.current?.close()
    } catch {
      setError('Couldn’t reload the profile automatically.')
    } finally { setBusy(false) }
  }
  const form = { ...props, live, busy, save }
  return <dialog className="yp-editor" ref={dialog} aria-label="Edit profile" onClose={close}
    onCancel={e => { if (busy) e.preventDefault() }}>
    <header>
      <div><small>@{space.handle}</small><h2>{target.mode === 'links' ? 'Edit link names' : target.mode === 'section' ? 'Edit section' : 'Edit profile'}</h2></div>
      <button type="button" disabled={busy} aria-label="Close editor" onClick={() => dialog.current?.close()}><X size={20}/></button>
    </header>
    {error && <p role="alert">{error}</p>}
    {saved ? <p role="status">{busy ? 'Updating your profile…' : 'Saved. Refresh to see your changes.'}</p>
      : state?.identity ? <IdentityForm {...form} identity={state.identity} />
      : state?.config ? <QuickForm {...form} config={state.config} />
      : !error && <p role="status">Opening profile…</p>}
    {!state && error && live && <a href={'/yullo/spaces/' + id + '/appearance2'}>Open Appearance</a>}
  </dialog>
}

function Actions({ space, busy, live, valid, submit }: FormProps & { valid: boolean; submit: () => void }) {
  return <footer>
    {live && <a href={'/yullo/spaces/' + space.id + '/appearance2'}>Open Appearance <ArrowUpRight size={15}/></a>}
    <button type="button" disabled={busy || !valid} onClick={submit}><Check size={17}/>
      {busy ? 'Saving…' : live ? 'Update live profile' : 'Apply to preview'}</button>
  </footer>
}

function Preview({ poster, space, label, title, body, film }: Props & {
  label?: string; title: string; body?: string; film?: boolean
}) {
  return <div className="ype-preview" aria-hidden="true">
    <div className="ype-photo">
      {poster && <img src={poster} referrerPolicy="no-referrer" alt=""
        style={{ objectPosition: 'center ' + (space.presentationConfig?.profileImagePosition ?? 21) + '%' }} />}
      <small>Preview</small>
      {film ? <i><Play size={20} fill="currentColor" /></i> : label && <b>{label}</b>}
    </div>
    <div><strong>{title}</strong>{body && <p>{body}</p>}</div>
  </div>
}

function IdentityForm(props: FormProps & { identity: IdentityFormResponse }) {
  const { identity, space, save, busy } = props
  const [name, setName] = useState(identity.display_name)
  const [bio, setBio] = useState(identity.description || space.description || '')
  const links = space.socialLinks || []
  const [labels, setLabels] = useState(identity.profile_link_labels || {})
  const editingLinks = props.target.mode === 'links'
  const changedBio = bio.trim() !== (identity.description || space.description || '').trim()
  const valid = editingLinks ? links.some(url => (labels[url] || '').trim() !== (identity.profile_link_labels?.[url] || ''))
    : !!name.trim() && (changedBio || name.trim() !== identity.display_name)
  function submit() {
    save({ identity: editingLinks ? {
      profile_link_labels: Object.fromEntries(links.filter(url => labels[url]?.trim()).map(url => [url, labels[url].trim()])),
    } : {
      ...(name.trim() !== identity.display_name ? { display_name: name.trim() } : {}), ...(changedBio ? { description: bio.trim(), description_source: 'owner' as const } : {}),
    } })
  }
  return <>
    <div className="ype-body">
      <Preview {...props} title={editingLinks ? space.displayName : name || 'Your name'}
        body={editingLinks ? 'Choose a name for each link. Leave it blank to use the default.' : bio} />
      <fieldset disabled={busy}>
        {editingLinks ? links.map(url => {
          const info = linkInfo(url)
          return info && <label key={url}>{info.name} <small>{info.host + info.path}</small>
            <input value={labels[url] || ''} maxLength={60} placeholder={info.name}
              onChange={e => setLabels({ ...labels, [url]: e.target.value })} />
          </label>
        }) : <>
          <label>Display name<input value={name} maxLength={200} onChange={e => setName(e.target.value)} /></label>
          <label>Bio<textarea value={bio} rows={5} maxLength={280} onChange={e => setBio(e.target.value)} />
            <small>{bio.length} / 280 · {bio.length > 90 ? 'Shown in About' : 'Shown on your cover'}</small></label>
        </>}
      </fieldset>
    </div>
    <Actions {...props} valid={valid} submit={submit} />
  </>
}

function QuickForm(props: FormProps & { config: SpacePresentationConfig }) {
  const { config, activeId, target, save, busy } = props
  const rows = config.customSections || []
  const [mode, setMode] = useState(target.mode)
  const [url, setUrl] = useState(config.profileReel?.url || '')
  const [caption, setCaption] = useState(config.profileReel?.caption || '')
  const [sectionId, setSectionId] = useState(target.sectionId || activeId || '')
  const [drafts, setDrafts] = useState<Record<string, CustomSection>>({})
  const [newSection] = useState<CustomSection>(() => ({
    id: crypto.randomUUID(), title: '', kind: 'text', visible: true, description: '', layout: 'list',
    items: [{ type: 'text', id: crypto.randomUUID(), text: '' }],
  }))
  const existing = rows.find(s => s.id === sectionId && s.visible)
  const row = drafts[sectionId] || existing || newSection
  const update = (patch: Partial<CustomSection>) => setDrafts({ ...drafts, [sectionId]: { ...row, ...patch } })
  const question = row.profilePin?.question || ''
  const text = row.items.find(item => item.type === 'text')
  const film = mode === 'reel'
  const source = reelUrl(url)
  const needsPin = mode === 'question' || !!existing?.profilePin?.question
  const atLimit = !existing && rows.length >= maxCustomSections
  const changedReel = config.profileAction !== 'reel' || source?.href !== config.profileReel?.url || caption.trim() !== config.profileReel?.caption
  const valid = film ? !!source && !!caption.trim() && changedReel : row !== existing && !atLimit && (!needsPin || !!question.trim()) &&
    (mode === 'section' || !text || !!text.text.trim())
  function submit() {
    if (!valid) return
    if (film && source) {
      save({ config: { ...config, profileAction: 'reel', profileReel: { url: source.href, caption: caption.trim() } } })
      return
    }
    const next = { ...row, title: row.title.trim() || (existing ? '' : question.trim()),
      profilePin: question.trim() ? { x: 7, y: 89, ...row.profilePin, question: question.trim() } : null }
    const customSections = existing ? rows.map(s => s.id === next.id ? next : s) : [...rows, next]
    save({ config: { ...config, customSections }, focus: next.profilePin ? next.id : undefined })
  }
  const short = row.title.trim()
  const pinLabel = short && short.length <= 26 ? short : question
  return <>
    <div className="ype-body">
      {film ? <Preview {...props} film title={caption || 'Your reel caption'} body={source?.hostname} /> :
        <Preview {...props} label={pinLabel} title={question || row.title || 'Your question'}
          body={text?.text || row.description || (existing ? 'Opens your section' : 'Your answer appears here.')} />}
      <fieldset disabled={busy}>
        {mode !== 'section' && <div className="ype-tabs" role="group" aria-label="Edit content">
          <button type="button" aria-pressed={!film} onClick={() => setMode('question')}><MapPin size={16}/> Cover question</button>
          <button type="button" aria-pressed={film} onClick={() => setMode('reel')}><Clapperboard size={16}/> Reel</button>
        </div>}
        {film ? <>
          <label>Instagram post or video link<input type="url" placeholder="https://www.instagram.com/reel/…" maxLength={2083}
            value={url} onChange={e => setUrl(e.target.value)} /></label>
          {url && !source && <small>Use a public Instagram reel, post or direct HTTPS video file.</small>}
          <label>Caption<textarea rows={3} maxLength={140} placeholder="What’s in the reel?" value={caption}
            onChange={e => setCaption(e.target.value)} /><small>{caption.length} / 140</small></label>
          {config.profileAction !== 'reel' && <small>This reel replaces your main button.</small>}
        </> : <>
          {mode === 'question' && <div className="ype-select">
            <label>Linked section<select value={existing?.id || ''} onChange={e => setSectionId(e.target.value)}>
              <option value="">New question and answer</option>
              {rows.filter(s => s.visible && s.items.length).map(s => <option key={s.id} value={s.id}>{s.title || s.kind}</option>)}
            </select></label>
            <button type="button" onClick={() => setSectionId('')} disabled={!existing || rows.length >= maxCustomSections}><Plus size={16}/> New</button>
          </div>}
          <label>Section title<input maxLength={100} value={row.title} onChange={e => update({ title: e.target.value })} placeholder="The red jacket" />
            {needsPin && <small>{short && short.length <= 26 ? 'This title appears on your cover.' : 'Use up to 26 characters to show the title on your cover.'}</small>}
          </label>
          {mode === 'section' && <label>Description<textarea rows={2} maxLength={500} value={row.description}
            onChange={e => update({ description: e.target.value })} /></label>}
          <label>{needsPin ? 'Question' : 'Cover question (optional)'}<input maxLength={100} value={question}
            placeholder="Where’s the jacket from?" onChange={e => update({ profilePin: { x: 7, y: 89, ...row.profilePin, question: e.target.value } })} /></label>
          {row.items.map((item, index) => {
            if (mode !== 'section' && item !== text) return null
            if (item.type !== 'text' && item.type !== 'image' && item.type !== 'link') return null
            const change = (value: string) => update({ items: row.items.map(other => other.id !== item.id ? other :
              item.type === 'text' ? { ...item, text: value } : item.type === 'image' ? { ...item, caption: value } : { ...item, label: value }) })
            return item.type === 'text'
              ? <label key={item.id}>{item === text && needsPin ? 'Your answer' : 'Text ' + (index + 1)}
                <textarea rows={3} maxLength={3000} value={item.text} onChange={e => change(e.target.value)} placeholder="What should visitors know?" /></label>
              : <label key={item.id}>{item.type === 'image' ? 'Photo caption' : 'Link name'}
                <input maxLength={item.type === 'image' ? 240 : 120} value={item.type === 'image' ? item.caption : item.label}
                  onChange={e => change(e.target.value)} /></label>
          })}
          {!text && needsPin && <small>Tapping the question opens this section.</small>}
          {atLimit && <small>Section limit reached. Choose an existing section.</small>}
        </>}
      </fieldset>
    </div>
    <Actions {...props} valid={valid} submit={submit} />
  </>
}
