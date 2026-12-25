// Where the two pictures strata-react's `Picture` does not draw come from: an icon inside an SVG, and a story's
// picture. The app says (`web/src/pictures.tsx`); with no one saying, the bundled files and no story picture.
import { createContext, useContext, useState } from 'react'
import { Picture, withBase } from 'strata-react'

export type PictureAddresses = {
  /** `set:icon` to the library's address for it, or null for the bundled file. */
  picture: (name: string) => string | null
  /** A story's picture, or null when there is no library to ask. */
  story: (id: string) => string | null
}

export const Addresses = createContext<PictureAddresses>({ picture: () => null, story: () => null })

/** A named picture as an SVG `<image>`: the library's, or the bundled file where that fails. */
export function SvgPicture({ name, x, y }: { name: string; x: number; y: number }) {
  const [set, icon] = name.split(':')
  const served = useContext(Addresses).picture(name)
  const [failed, setFailed] = useState<string | null>(null)
  const bundled = withBase(`/pictures/${set}/${icon}.svg`)
  return <image href={served === null || served === failed ? bundled : served} onError={() => setFailed(served)} x={x} y={y} width={0.9} height={0.9} />
}

/** A listening story's picture, large where the speaker would be; the speaker where the library cannot show it. */
export function StoryPicture({ id, fallback }: { id: string; fallback: string }) {
  const src = useContext(Addresses).story(id)
  const [failed, setFailed] = useState<string | null>(null)
  if (src === null || src === failed) return <Picture name={fallback} label="" className="mx-auto size-64 max-w-full" />
  return <img src={src} alt="" onError={() => setFailed(src)} className="mx-auto size-64 max-w-full" />
}
