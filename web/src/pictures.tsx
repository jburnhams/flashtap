// Pictures come straight from strata-etch, asked by concept, when the server says where it is
// (`FLASHTAP_ETCH_BROWSER_URL`). Until it answers, and wherever the library does not, the bundled files are drawn.
import { useMemo, type ReactNode } from 'react'
import { PictureSources, useLoad } from 'strata-react'
import { Addresses, type PictureAddresses } from '../play/pictures'
import { api, keys, type PictureLibrary } from './api'

export function addresses(library: PictureLibrary | undefined): PictureAddresses {
  const base = library?.url ?? ''
  return {
    picture: name => {
      const held = base ? library?.pictures[name] : undefined
      if (!held) return null
      const query = new URLSearchParams([['look', name.split(':')[0]!], ...held.tags.map(tag => ['tag', tag])])
      return `${base}api/v1/concepts/${held.concept_id}/picture?${query}`
    },
    story: id => (base ? `${base}api/v1/picture?${new URLSearchParams({ name: `story ${id}` })}` : null),
  }
}

export function LibraryPictures({ children }: { children: ReactNode }) {
  const library = useLoad({ queryKey: keys.pictures, queryFn: () => api.pictureLibrary(), staleTime: Infinity })
  const data = library.status === 'ready' ? library.data : undefined
  const from = useMemo(() => addresses(data), [data])
  return (
    <Addresses.Provider value={from}>
      <PictureSources source={from.picture}>{children}</PictureSources>
    </Addresses.Provider>
  )
}
