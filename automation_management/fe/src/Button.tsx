import type { ButtonHTMLAttributes } from 'react';
import { Loader2 } from 'lucide-react';

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'outline' | 'ghost';
  size?: 'sm';
  isLoading?: boolean;
};

export function Button({ variant = 'primary', size, isLoading, className = '', children, disabled, ...props }: Props) {
  return <button type="button" {...props} disabled={disabled || isLoading} aria-busy={isLoading}
    data-variant={variant} data-size={size} className={'action ' + className}>
    {isLoading && <Loader2 aria-hidden size={16} className="motion-safe:animate-spin" />}
    {children}
  </button>;
}
