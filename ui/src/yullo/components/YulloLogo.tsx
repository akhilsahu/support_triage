import headerMotion from '../../assets/images/logos/yullo/header-motion.webp'
import headerStill from '../../assets/images/logos/yullo/header-still.png'
import markMotion from '../../assets/images/logos/yullo/mark-motion.webp'
import wordmarkMotion from '../../assets/images/logos/yullo/wordmark-motion.webp'
import { yulloConfig } from '../config'

const { assets } = yulloConfig
const motionAllowed = '(prefers-reduced-motion: no-preference)'

export function YulloMark({ className, animated, alt = 'Yullo' }: {
  className: string
  animated?: boolean
  alt?: string
}) {
  return (
    <picture className={`relative block aspect-square shrink-0 ${className}`}>
      {animated && <source media={motionAllowed} type="image/webp" srcSet={markMotion} />}
      <img src={assets.logo} alt={alt} className="absolute inset-0 size-full rounded-[22%]" />
    </picture>
  )
}

// The artwork inherits the surrounding ink on dark and owner-themed surfaces.
function logoMask(src: string) {
  const mask = `url("${src}") center / contain no-repeat`
  return { mask, WebkitMask: mask }
}

export function YulloWordmark({ className, decorative }: { className: string; decorative?: boolean }) {
  return (
    <span
      role="img"
      aria-label="Yullo"
      aria-hidden={decorative}
      className={`aspect-[220/103] shrink-0 bg-current ${className}`}
      style={logoMask(assets.wordmark)}
    />
  )
}

export function YulloLogo({ className, animated }: { className: string; animated?: boolean }) {
  // The letters and the yellow tile move together in one fixed-size frame.
  if (animated) {
    return (
      <picture className={`relative block aspect-[61/20] shrink-0 ${className}`}>
        <source media={motionAllowed} type="image/webp" srcSet={headerMotion} />
        <img src={headerStill} width={244} height={80} alt="Yullo" className="absolute inset-0 size-full" />
      </picture>
    )
  }

  return (
    <span className={`flex shrink-0 items-center gap-1.5 text-black ${className}`}>
      <YulloMark className="h-full" alt="" />
      <YulloWordmark className="h-[88%]" />
    </span>
  )
}

export function YulloIntro({ className }: { className: string }) {
  return (
    <picture className={`block overflow-hidden rounded-2xl bg-[#FFFC00] ${className}`}>
      <source media={motionAllowed} type="image/webp" srcSet={wordmarkMotion} />
      <img src={assets.wordmark} alt="Yullo" className="aspect-[440/199] w-full object-contain motion-reduce:px-[14.5%]" />
    </picture>
  )
}

export function AuraMark() {
  return (
    <span aria-hidden="true" className="mt-1 flex size-8 shrink-0 items-center justify-center rounded-full border border-[var(--presentation-border)] bg-[var(--presentation-accent-soft)] text-[var(--presentation-accent-ink)] shadow-sm">
      <span className="size-6 bg-current" style={logoMask(assets.logoTransparent)} />
    </span>
  )
}

export function YulloLoading() {
  return (
    <div role="status" className="flex min-h-screen items-center justify-center bg-[#F6F7F8]">
      <YulloMark className="size-12 motion-safe:animate-pulse" alt="Loading Yullo" />
    </div>
  )
}
