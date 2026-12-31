import { Star } from 'lucide-react'

export function RatingStars({ rating }: { rating: number }) {
  return <span className="inline-flex shrink-0 gap-0.5" aria-label={rating + ' out of 5'} role="img">
    {[0, 1, 2, 3, 4].map(index => {
      const fill = Math.min(1, Math.max(0, rating - index))
      return <span key={index} className="relative">
        {fill < 1 && <Star size={13} aria-hidden className="opacity-60" />}
        {fill > 0 && <Star size={13} aria-hidden fill="currentColor" className="review-star"
          style={fill < 1 ? { position: 'absolute', inset: 0, clipPath: `inset(0 ${(1 - fill) * 100}% 0 0)` } : undefined} />}
      </span>
    })}
  </span>
}
