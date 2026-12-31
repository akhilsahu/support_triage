import yulloLogo from '../../assets/images/logos/yullo/mark.svg'
import yulloSymbol from '../../assets/images/logos/yullo/symbol.svg'
import yulloWordmark from '../../assets/images/logos/yullo/wordmark.svg'
import { yulloHome, yulloOrigin } from './publicPages'

/**
 * Yullo Brand System & Configuration
 * 
 * Philosophy: "You’ve built something worth finding. Yullo helps the right people find their way to it."
 * Arc: Yullo Link -> Aura -> Yullo Network
 */

const { heroLead, heroEnding } = yulloHome
const heroTitle = `${heroLead} ${heroEnding}`

export const yulloConfig = {
  brandName: 'Yullo',
  domain: 'yullo.co',
  siteUrl: yulloOrigin,
  
  // Brand Assets
  assets: {
    logo: yulloLogo,
    logoTransparent: yulloSymbol,
    wordmark: yulloWordmark,
    favicon: '/yullo/favicon.svg',
    touchIcon: '/yullo/apple-touch-icon.png',
  },
  
  // Palette Tokens
  colors: {
    background: '#F9FBFF',
    yellow: '#FFFC00',
    yellowDepth: 'linear-gradient(135deg, #FFFC00 0%, #FFFC66 100%)',
    navy: '#101828',
    slate: '#667085',
    cyan: '#4CD8FF',
    blue: '#6695FF',
    violet: '#A98CFF',
    darkBg: '#0B1020',
  },

  // Nomenclature
  nomenclature: {
    title: `Yullo — ${heroTitle}`,
    link: 'Yullo Link',
    aura: 'Aura',
    network: 'Yullo Network',
    tagline: 'Claim your Link. Build your Aura. Join the Network.',
    heroEyebrow: 'THE INTERNET IS CHANGING',
    heroLead,
    heroEnding,
    heroTitle: `${heroTitle}.`,
    heroSubtitle: yulloHome.subtitle,
  },

  // Typography Tokens
  typography: {
    headingFont: 'Satoshi',
    bodyFont: 'Instrument Sans',
    headingClass: 'font-satoshi',
    bodyClass: 'font-instrument',
  },

  // Home presentation options
  home: {
    sections: [] // Empty implies defaults
  },
}

export function isYulloHostname(): boolean {
  return window.location.hostname === 'yullo.co' || window.location.hostname.endsWith('.yullo.co')
}

export function yulloLandingPath(): string {
  if (/^\/yullo_original\/?$/.test(window.location.pathname)) return '/yullo_original'
  return isYulloHostname() ? '/' : '/yullo'
}

import { API_CONFIG } from '../../config/api'

/**
 * Validates handle availability on-demand against backend API without exposing reserved keywords.
 */
export async function checkHandleAvailability(slug: string): Promise<{ available: boolean; reserved: boolean; reason?: string }> {
  if (!slug || slug.trim().length < 2) {
    return { available: false, reserved: false, reason: 'too_short' }
  }
  try {
    const res = await fetch(`${API_CONFIG.baseURL}${API_CONFIG.endpoints.yulloCheckHandle(slug.trim())}`)
    if (!res.ok) return { available: false, reserved: false, reason: 'error' }
    return await res.json()
  } catch {
    return { available: false, reserved: false, reason: 'network_error' }
  }
}

/**
 * Resolves the display domain for Yullo links.
 * In browser environment, defaults to the active host (e.g. localhost:3000 during dev, or yullo.co in prod).
 * Use mode='brand' when you strictly want the canonical brand domain 'yullo.co'.
 */
export function getBaseDomain(mode: 'active' | 'brand' = 'active'): string {
  if (mode === 'active' && typeof window !== 'undefined' && window.location?.host) {
    return window.location.host;
  }
  return yulloConfig.domain || 'yullo.co';
}

