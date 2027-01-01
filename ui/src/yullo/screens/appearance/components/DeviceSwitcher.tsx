import { Monitor, Smartphone } from 'lucide-react'

export type PreviewDevice = 'desktop' | 'mobile'

export function DeviceSwitcher({ value, onChange }: { value: PreviewDevice; onChange: (value: PreviewDevice) => void }) {
  return (
    <div className="appearance-device-switcher" aria-label="Preview device">
      <button aria-pressed={value === 'desktop'} onClick={() => onChange('desktop')} aria-label="Desktop" title="Desktop"><Monitor size={16} /> <span>Desktop</span></button>
      <button aria-pressed={value === 'mobile'} onClick={() => onChange('mobile')} aria-label="Mobile" title="Mobile"><Smartphone size={16} /> <span>Mobile</span></button>
    </div>
  )
}
