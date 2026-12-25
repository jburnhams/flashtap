import { cn, Picture as IconPicture, withBase } from 'strata-react'

/** A picture by name: strata-react's icons (`noto:`, `lucide:`), or artwork made for a template (`art:`, flashtap.artwork).
 * Always beside or inside something that names it, so the artwork is hidden from a screen reader. */
export function Picture({ name, label, className }: { name: string; label: string; className?: string }) {
  if (!name.startsWith('art:')) return <IconPicture name={name} label={label} className={className} />
  return <img src={withBase(`/pictures/art/${name.slice(4)}.svg`)} alt="" aria-hidden draggable={false} className={cn('inline-block', className)} />
}
