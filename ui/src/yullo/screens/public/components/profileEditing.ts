import { createContext } from 'react'
import type { PublicSpace } from '../../../services/aura/types'

export type EditTarget = { mode: 'question' | 'reel' | 'section' | 'identity' | 'links'; sectionId?: string }
export const ProfileEditing = createContext<{
  open: (target: EditTarget) => void
  live: boolean
} | null>(null)
export const RefreshPublicProfile = createContext<((space: PublicSpace) => Promise<void>) | null>(null)
