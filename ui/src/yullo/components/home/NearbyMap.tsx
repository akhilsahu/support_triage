import { MapPin } from 'lucide-react';

export function NearbyMap() {
  return <svg className="nearby-map" aria-hidden="true" viewBox="0 0 480 220" fill="none">
    <defs>
      <pattern id="nearby-streets" width="82" height="60" patternUnits="userSpaceOnUse" patternTransform="rotate(-24)">
        <path d="M0 0H82V60H0ZM0 30H82M26 0V60M54 30V60" stroke="currentColor" strokeOpacity=".18" strokeWidth="1.7" />
      </pattern>
    </defs>
    <path d="M0 0H480V220H0Z" fill="url(#nearby-streets)" />
    <path d="M184 -5C230 58 389 25 368 112S443 175 496 201" stroke="#19bada" strokeOpacity=".26" strokeWidth="26"/>
    <path d="M54 204L256 114L308 227M182 0L252 114L486 12M381 -6L480 150" stroke="currentColor" strokeOpacity=".25" strokeWidth="5" />
    <path d="M94 157L167 125L191 175L296 129L265 62L337 29L376 108L470 67" stroke="currentColor" strokeWidth="2.5" strokeDasharray="5 6" strokeLinecap="round" />
    <circle cx="94" cy="157" r="7" fill="#14b8a6" stroke="white" strokeWidth="3" />
    <circle cx="376" cy="108" r="7" fill="#f472b6" stroke="white" strokeWidth="3" />
    <circle cx="296" cy="129" r="63" fill="var(--accent-solid)" fillOpacity=".13" stroke="currentColor" strokeOpacity=".28" />
    <circle cx="296" cy="129" r="41" stroke="currentColor" strokeOpacity=".4" />
    <ellipse cx="296" cy="131" rx="15" ry="5" fill="currentColor" opacity=".28" />
    <MapPin x="260" y="60" size={72} strokeWidth={1.4} fill="var(--accent-solid)" stroke="var(--accent-on-solid)" />
  </svg>;
}
