import { cn, Picture as IconPicture, withBase } from 'strata-react'

/** A picture by name: strata-react's icons (`noto:`, `lucide:`), or artwork made for a template (`art:`, flashtap.artwork). */
export function Picture({ name, label, className }: { name: string; label: string; className?: string }) {
  if (!name.startsWith('art:')) return <IconPicture name={name} label={label} className={className} />
  return <img src={withBase(`/pictures/art/${name.slice(4)}.svg`)} alt={label} aria-hidden={label === '' ? true : undefined} draggable={false} className={cn('inline-block', className)} />
}
