import { z } from 'zod'

export const sectionTypeSchema = z.enum([
  'identity', 'services', 'portfolio', 'products', 'location', 'featured', 'prompt_starters', 'upcoming_events',
])

export const maxCustomSections = 16
export const maxSectionItems = 24
export const maxSheetAxis = 1000
export const maxSheetItems = 1000
export const defaultProfileImagePosition = 21
export const profileOverlayBioLimit = 82
const itemId = z.string().uuid()
const customSectionSchema = z.object({
  id: itemId,
  kind: z.enum(['gallery', 'subspaces', 'collection', 'text', 'custom']),
  profilePin: z.object({
    question: z.string().max(100),
    x: z.number().int().min(0).max(100),
    y: z.number().int().min(0).max(100),
  }).nullish(),
  grid: z.object({
    columns: z.number().int().min(1).max(maxSheetAxis),
    rows: z.number().int().min(1).max(maxSheetAxis),
    cells: z.preprocess(cells => Array.isArray(cells)
      ? Object.fromEntries(Object.entries(cells).filter(([, id]) => id != null)) : cells,
    z.record(z.string().regex(/^(0|[1-9]\d{0,5})$/), itemId)),
  }).nullish(),
  title: z.string().max(100),
  description: z.string().max(500),
  visible: z.boolean(),
  layout: z.enum(['grid', 'list', 'carousel']),
  items: z.array(z.discriminatedUnion('type', [
    z.object({ id: itemId, type: z.literal('image'), assetId: itemId, caption: z.string().max(240) }),
    z.object({ id: itemId, type: z.literal('subspace'), spaceId: itemId }),
    z.object({ id: itemId, type: z.literal('collection'), sectionId: itemId }),
    z.object({ id: itemId, type: z.literal('text'), text: z.string().max(3000) }),
    z.object({ id: itemId, type: z.literal('link'), label: z.string().max(120), url: z.string().url().max(2083) }),
  ])).max(maxSheetItems),
}).refine(row => row.kind === 'custom' ? !!row.grid : row.items.length <= maxSectionItems)

export type CustomSection = z.infer<typeof customSectionSchema>
export type SectionGrid = NonNullable<CustomSection['grid']>
export type SectionItem = CustomSection['items'][number]

export const presentationConfigSchema = z.object({
  customSections: z.array(customSectionSchema).max(maxCustomSections).optional(),
  schemaVersion: z.literal(1),
  replyStyle: z.enum(['default', 'friendly', 'concise', 'detailed']).optional(),
  reader: z.object({ featured: z.boolean().nullish(), openingPage: z.number().int().min(1).max(10000).optional(), label: z.string().min(1).max(80), ids: z.array(z.string().uuid()).max(64) }).nullable().optional(),
  themePreset: z.enum([
    'clean', 'professional', 'technical', 'warm', 'editorial', 'visual',
    'bold', 'minimal', 'personal', 'community', 'trustworthy',
  ]),
  landingEmphasis: z.enum(['balanced', 'visual', 'services', 'local', 'minimal']),
  accent: z.enum(['yullo', 'blue', 'cyan', 'violet', 'coral', 'forest', 'neutral']),
  accentColor: z.string().regex(/^#[0-9a-fA-F]{6}$/).nullable().optional(),
  backgroundColor: z.string().regex(/^#[0-9a-fA-F]{6}$/).nullable().optional(),
  haloColor: z.string().regex(/^#[0-9a-fA-F]{6}$/).nullable().optional(),
  artworkSource: z.enum(['auto', 'instagram', 'uploads', 'links', 'none']).optional(),
  reviewsEnabled: z.boolean().optional(),
  chatStyle: z.enum(['classic', 'bubbles', 'showcase', 'profile', 'profile2', 'products']).optional(),
  profileCoverMode: z.enum(['auto', 'cover', 'portrait', 'graphic']).optional(),
  profileAction: z.enum(['auto', 'link', 'booking', 'ask', 'reel']).optional(),
  profileReel: z.object({ url: z.string().url().max(2083), caption: z.string().trim().min(1).max(140) }).nullish(),
  profileImagePosition: z.number().int().min(0).max(100).optional(),
  canvasPattern: z.enum(['plain', 'dots', 'grid', 'lines']).optional(),
  showSubspaces: z.boolean().optional(),
  dynamicPosts: z.boolean().optional(),
  keepDesign: z.boolean().optional(),
  keepSections: z.array(sectionTypeSchema).max(8).optional(),
  manualSectionOrder: z.boolean().optional(),
  headingFont: z.enum(['theme', 'sans', 'serif', 'mono']).optional(),
  cardCorners: z.enum(['theme', 'square', 'soft', 'round']).optional(),
  galleryLayout: z.enum(['collage', 'pairs', 'stack']).optional(),
  sampledColors: z.object({
    background_color: z.string().regex(/^#[0-9a-fA-F]{6}$/).optional(),
    halo_color: z.string().regex(/^#[0-9a-fA-F]{6}$/).optional(),
    accent_color: z.string().regex(/^#[0-9a-fA-F]{6}$/).optional(),
  }).strict().optional(),
  galleryVideoIds: z.array(z.string().uuid()).max(32).nullable().optional(),
  backgroundTreatment: z.enum(['soft', 'light', 'dark', 'image']),
  hero: z.object({
    visible: z.boolean().optional(),
    assetId: z.string().uuid().nullable().optional(),
    layout: z.enum(['centered', 'image_left', 'image_right', 'image_background']),
  }).strict(),
  sections: z.array(z.object({
    type: sectionTypeSchema,
    variant: z.string().max(80).nullable().optional(),
    visible: z.boolean(),
  }).strict()).refine(
    (sections) => new Set(sections.map((section) => section.type)).size === sections.length,
    'Sections must be unique',
  ).refine(
    (sections) => sections.some((section) => section.type === 'identity'),
    'Identity section is required',
  ),
  contentLayout: z.enum(['left', 'center', 'right', 'stretch']).optional().default('center'),
  visualDensity: z.enum(['minimal', 'balanced', 'expressive']),
  networkIntensity: z.enum(['none', 'very_low', 'low']),
  presentationSource: z.enum(['default', 'aura', 'owner']),
}).strict()

export type SpacePresentationConfig = z.infer<typeof presentationConfigSchema>
export type PresentationSection = SpacePresentationConfig['sections'][number]

export const defaultPresentationConfig = (purpose = 'business'): SpacePresentationConfig => {
  const defaults: Record<string, { theme: SpacePresentationConfig['themePreset']; emphasis: SpacePresentationConfig['landingEmphasis'] }> = {
    business: { theme: 'clean', emphasis: 'services' },
    creator: { theme: 'editorial', emphasis: 'visual' },
    person: { theme: 'minimal', emphasis: 'minimal' },
    organization: { theme: 'community', emphasis: 'balanced' },
  }
  const selected = defaults[purpose] || defaults.business
  return {
    schemaVersion: 1,
    themePreset: selected.theme,
    landingEmphasis: selected.emphasis,
    accent: 'yullo',
    backgroundTreatment: 'soft',
    hero: { layout: 'centered' },
    sections: [
      { type: 'identity', visible: true },
      { type: 'upcoming_events', visible: true },
      { type: 'services', visible: true },
      { type: 'portfolio', visible: true },
      { type: 'products', visible: true },
      { type: 'location', visible: true },
      { type: 'featured', visible: true },
      { type: 'prompt_starters', visible: true },
    ],
    contentLayout: 'center',
    visualDensity: 'balanced',
    networkIntensity: 'very_low',
    presentationSource: 'default',
  }
}
