import { useContext } from 'react'
import { cn, Picture as IconPicture } from 'strata-react'
import { Addresses } from './pictures'

/** A picture by name: strata-react's icons (`noto:`, `lucide:`), or artwork made for a template (`art:`, flashtap.artwork).
 * Always beside or inside something that names it, so the artwork is hidden from a screen reader. */
export function Picture({ name, label, className }: { name: string; label: string; className?: string }) {
  const from = useContext(Addresses)
  if (!name.startsWith('art:')) return <IconPicture name={name} label={label} className={className} />
  const src = from.picture(name)
  // With no library to ask there is no artwork, and no round names any.
  return src ? <img src={src} alt="" aria-hidden draggable={false} className={cn('inline-block', className)} /> : null
}
