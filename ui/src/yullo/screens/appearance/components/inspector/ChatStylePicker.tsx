import { Eye, Image } from 'lucide-react'
import { canvasBaseColor, presentationThemeStyle } from '../../presentation/themeTokens'
import { defaultProfileImagePosition, type SpacePresentationConfig } from '../../presentation/schema'

const styles = [
  ['classic', 'Classic', 'Soft questions and open replies.'],
  ['bubbles', 'Bubbles', 'Two-sided bubbles in your Space colors.'],
  ['showcase', 'Showcase', 'Bold headers, question bubbles and link cards in your accent color.'],
  ['profile', 'Profile', 'A cover photo, headline questions and compact replies.'],
  ['products', 'Products', 'A photo catalog with swipeable galleries and direct shop links.'],
  ['profile2', 'Profile 2.0', 'A flexible cover, pinned questions and featured sections.'],
] as const

export function ChatStylePicker({ config, onChange, onPreview, onCover, isSubspace, hasBooking }: {
  config: SpacePresentationConfig
  onChange: (config: SpacePresentationConfig) => void
  onPreview: () => void
  isSubspace?: boolean
  hasBooking?: boolean
  onCover?: () => void
}) {
  const choose = (id: typeof styles[number][0]) => {
    if (value === id) return
    if (id !== 'products') return onChange({ ...config, chatStyle: id })
    const products = config.sections.find(row => row.type === 'products')
    const sections = config.sections.map(row => row === products ? { ...row, visible: true } : row)
    if (!products) sections.splice(sections.findIndex(row => row.type === 'identity') + 1, 0,
      { type: 'products', visible: true })
    onChange({ ...config, chatStyle: id, sections })
  }
  const value = config.chatStyle ?? 'classic'
  const hasLink = config.customSections?.some(section => section.visible && section.items.some(item => item.type === 'link'))
  const theme = presentationThemeStyle(config)
  const accent = theme['--presentation-accent']
  const originalColors = accent.toUpperCase() === '#FFFC00' && canvasBaseColor(config).toUpperCase() === '#FFFFFF'
  return (
    <section className="appearance-inspector-section studio-chat-picker" aria-label="Chat style">
      <h2>Chat style</h2>
      <button type="button" className="studio-chat-preview" onClick={onPreview}><Eye size={16} /> Preview chat</button>
      <div className="studio-chat-options">
        {styles.filter(([id]) => id !== 'profile2' || !isSubspace || value === id).map(([id, label, description]) => (
          <button key={id} type="button" data-style={id} aria-pressed={value === id} title={description}
            onClick={() => choose(id)}>
            {id === 'products' ? <svg viewBox="0 0 90 60" aria-hidden="true">
              <rect width="90" height="60" rx="8" fill="#17171a" />
              {[0, 1].map(i => <g key={i} transform={'translate(' + (5 + 41*i) + ' 5)'}>
                <rect width="38" height="34" rx="5" fill={i ? '#c4bafb' : '#efece6'} />
                {i ? <path fill="#444877" d="M12 6h14l4 23H21l-2-15-2 15H8Z" />
                  : <path fill="#be3e35" d="M13 6l-9 5 4 8 4-2v12h14V17l4 2 4-8-9-5q-6 8-12 0" />}
                <rect y="38" width="26" height="3" rx="1" fill="white" />
                <rect y="44" width="38" height="6" rx="3" fill={accent} />
              </g>)}
            </svg> : id === 'profile2' ? <svg viewBox="0 0 90 60" aria-hidden="true">
              <rect width="90" height="60" rx="8" fill="#17171a" />
              <rect width="80" height="30" x="5" y="5" rx="5" fill="#9b9adf" />
              <circle cx="65" cy="16" r="7" fill="#ffe4c1"/>
              <path d="M52 35Q63 10 79 35" fill="#ce422e"/>
              <rect x="19" y="19" width="36" height="9" rx="4" fill={accent}/>
              <circle cx="13" cy="24" r="3" fill={accent}/>
              <path d="M10 44h32m7 0h30" stroke="white" strokeWidth="6" strokeLinecap="round"/>
              <path d="M7 53h20" stroke={accent} strokeWidth="2"/>
            </svg> : id === 'profile' ? <svg viewBox="0 0 90 60" aria-hidden="true">
              <rect width="90" height="60" rx="8" fill="#191918" />
              <path fill="#87bcdb" d="M5 26V11a6 6 0 0 1 6-6h68a6 6 0 0 1 6 6v15Z"/>
              <circle cx="61" cy="15" r="7" fill="#ffe6ba"/>
              <path fill="#385553" d="M5 26 26 13l20 10 11-4 8 3 20-10v14Z"/>
              <path d="M12 34h42M12 41h29" stroke="white" strokeWidth="4" strokeLinecap="round"/>
              <rect x="10" y="48" width="7" height="7" rx="2" fill={accent} />
              <path d="M22 51.5h43" stroke="#ccc" strokeWidth="3" strokeLinecap="round"/>
            </svg> : <svg viewBox="0 0 90 60" aria-hidden="true">
              <rect width="90" height="60" rx="8" fill={id === 'showcase' ? canvasBaseColor(config) : id === 'bubbles' ? '#e6e1fa' : '#f7f8fa'} />
              {id === 'showcase' && <path d="M0 8a8 8 0 0 1 8-8h74a8 8 0 0 1 8 8Z" fill={accent} />}
              <rect x="36" y="10" width="45" height="15" rx="7" fill={id === 'classic' ? '#e0e4ec' : id === 'bubbles' ? '#4335bc' : accent} />
              <path d="M45 17.5h26" stroke={id === 'showcase' ? theme['--presentation-accent-contrast'] : id === 'bubbles' ? 'white' : '#14151a'} strokeWidth="3" strokeLinecap="round" />
              {id === 'bubbles' ? <rect x="8" y="30" width="55" height="22" rx="9" fill="white" />
                : <rect x="8" y="32" width="12" height="12" rx={id === 'showcase' ? 3 : 6} fill={id === 'showcase' ? 'var(--studio-sun)' : '#b8bfce'} />}
              <path d="M26 37h33M26 44h22" transform={id === 'bubbles' ? 'translate(-8 0)' : undefined} stroke={id === 'showcase' ? theme['--presentation-text'] : '#20212a'} strokeWidth="3" strokeLinecap="round" />
            </svg>}
            {label}
            {value === id && <span aria-hidden="true" className="appearance-selected-dot" />}
          </button>
        ))}
      </div>
      {(value === 'profile' || value === 'profile2' || value === 'products') && <div className="studio-profile-tools">
        {onCover && <button type="button" className="studio-chat-palette" onClick={onCover}>
          <Image size={15} />{config.hero.assetId ? 'Change cover' : 'Choose cover'}
        </button>}
        {value === 'profile2' && <>
          <div className="yp-cover-picker" role="group" aria-label="Cover display">
            {(['auto', 'cover', 'portrait', 'graphic'] as const).map(mode =>
              <button type="button" key={mode} aria-pressed={(config.profileCoverMode ?? 'auto') === mode}
                onClick={() => onChange({ ...config, profileCoverMode: mode })}>{mode}</button>)}
          </div>
          <p>Auto frames small photos and uses initials without a photo. Choose Graphic to skip the photo.</p>
        </>}
        {config.hero.visible !== false && (value === 'profile' || config.profileCoverMode !== 'graphic') && <label>Photo position
          <input type="range" min="0" max="100" value={config.profileImagePosition ?? defaultProfileImagePosition}
            onChange={event => onChange({ ...config, profileImagePosition: event.currentTarget.valueAsNumber })} />
        </label>}
        {value === 'profile2' && <>
          <strong className="yp-action-heading">Featured action</strong>
          <div className="yp-cover-picker" role="group" aria-label="Featured action">
            {([['auto', 'Auto'], ['link', 'First link'], ['booking', 'Booking'], ['ask', 'Ask Aura'], ['reel', 'Reel']] as const).map(([action, label]) =>
              <button key={action} type="button" aria-pressed={(config.profileAction ?? 'auto') === action}
                disabled={(action === 'booking' && !hasBooking) || (action === 'link' && !hasLink) || (action === 'reel' && !config.profileReel)}
                onClick={() => onChange({ ...config, profileAction: action })}>{label}</button>)}
          </div>
          <p>Use Edit profile on the preview to add a reel and caption or pin a question.</p>
        </>}
        <p>{config.sections.some(section => section.type === 'identity' && section.visible)
          ? value === 'products' ? 'Add photos and shopping links under Content.' : value === 'profile2' ? 'Move questions and change their order under Content.' : 'Your opening image doubles as the chat cover.'
          : 'Show Identity under Content to display your cover.'}</p>
      </div>}
      {value === 'showcase' && <div className="mt-3">
        <p className="text-xs leading-relaxed text-[var(--text-secondary)]">Your accent colors the header, questions and links.</p>
        <button type="button" className="studio-chat-palette" disabled={originalColors}
          onClick={() => onChange({ ...config, accent: 'yullo', accentColor: null, backgroundColor: '#FFFFFF' })}>
          <span aria-hidden="true" />{originalColors ? 'Yellow & white applied' : 'Use yellow & white'}
        </button>
      </div>}
    </section>
  )
}
