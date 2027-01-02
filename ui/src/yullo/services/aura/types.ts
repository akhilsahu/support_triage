export interface UpcomingEvent {
  title: string
  url: string
  cover_url?: string | null
  starts_at: string
  location?: { name?: string; address?: string; map_url?: string } | null
  is_remote?: boolean | null
}

export interface GalleryVideo {
  id: string
  title: string
  url: string
  poster?: string | null
  sourceUrl: string
}

export interface CatalogProduct {
  id: string
  name: string
  category?: string | null
  description?: string | null
  photos: string[]
  price?: string | null
  currency?: string | null
  buyUrl: string
  similar: boolean
}

export interface PublicSpace {
  catalog?: CatalogProduct[]
  discoverable?: boolean
  readerResources?: { id: string; title: string; kind: "pdf" | "image"; pageCount?: number | null; href: string }[]
  ownerPreview?: boolean
  sharePath?: string
  diningMedia?: Record<string, {
    version: number
    menus: Record<string, string[]>
    photos: string[]
    curated?: boolean
    logo?: string | null
    listingUrl?: string | null
    provider?: string | null
    bookingUrl?: string | null
    reservationAvailable?: boolean
    menuUrl?: string | null
    menuLinks?: Record<string, string>
    offer?: { description?: string; kind?: 'dining' | 'booking'; checkAvailability?: boolean; validThrough?: string | null } | null
    offers?: { description?: string; kind?: 'dining' | 'booking'; checkAvailability?: boolean; validThrough?: string | null }[]
    useListingBooking?: boolean
    useListingAddress?: boolean
  }>
  postReels?: Record<string, string>
  galleryVideos?: GalleryVideo[]
  sectionImages?: { id: string; url: string; altText?: string | null }[]
  sectionPages?: { id: string; title: string; url: string; label: string; imageUrl: string | null }[]
  subspaceCards?: { title: string; url: string; label: string; imageUrl: string | null }[]
  recentPosts?: { id: string; title: string; url: string; excerpt: string; imageUrl: string | null; publishedAt: string | null }[]
  socialLinks?: string[]
  profileLinkLabels?: Record<string, string>
  upcomingEvents?: UpcomingEvent[]
  pageDetails?: { spaceType: string; typeLabel?: string | null; startsAt?: string | null; endsAt?: string | null; locationLabel?: string | null; locationUrl?: string | null; latitude?: number | null; longitude?: number | null; isRemote?: boolean } | null
  subspaceFields?: import('../../api/spaces').SubspaceFields | null
  isSubspace?: boolean
  id?: string
  handle: string
  displayName: string
  description: string
  avatarUrl?: string
  locationLabel?: string
  promptStarters?: string[]
  auraEnabled: boolean
  purpose?: string | null
  bookingLinks?: { id: string; label: string; url: string }[]
  // public action metadata
  websiteUrl?: string
  contactEmail?: string
  presentationConfig?: import('../../screens/appearance/presentation/schema').SpacePresentationConfig
  heroAsset?: { menuArtwork?: boolean; id: string; url: string; altText?: string | null } | null
  landingContent?: import('../../screens/appearance/preview/types').AppearancePreviewContent
}

export interface AuraEntitySnapshot {
  id: string
  space_id: string
  entity_type: string
  title: string
  payload_json: Record<string, unknown>
}

export type AuraUINode =
  | { type: 'publishedWorks'; keys: string[] }
  | { type: 'images'; imageIds: string[] }
  | { type: 'service'; entityId?: string; entity?: AuraEntitySnapshot }
  | { type: 'portfolio'; entityId?: string; entity?: AuraEntitySnapshot }
  | { type: 'location'; entityId?: string; entity?: AuraEntitySnapshot }
  | { type: 'actions'; entityIds?: string[]; entities?: AuraEntitySnapshot[] }

export interface Citation {
  id: string
  label: string
  snippet?: string
  sourceUrl?: string
}

export interface AuraResponse {
  uiVersion: 1
  text: string
  ui: AuraUINode[]
  citations?: Citation[]
  followups?: string[]
}

export type AuraEvent =
  | { type: 'message.start'; messageId: string }
  | { type: 'text.delta'; delta: string }
  | { type: 'citation.add'; citation: Citation }
  | { type: 'ui.add'; node: AuraUINode }
  | { type: 'followups'; items: string[] }
  | { type: 'message.done' }
  | { type: 'error'; message: string }

export interface ReaderSelection {
  rotation: number
  sourceId: string
  version: number
  page: number
  title?: string
  box: [number, number, number, number]
}

export interface AuraMessage {
  activeSubspaceId?: string
  selection?: ReaderSelection
  id: string
  role: 'user' | 'aura'
  text: string
  ui: AuraUINode[]
  citations?: Citation[]
  status: 'streaming' | 'complete' | 'error'
}
