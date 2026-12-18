import { useEffect } from 'react'

const APP = 'YouTube video explained'

/** "<page> · YouTube video explained" in the browser tab. */
export function useDocumentTitle(title?: string | null) {
  useEffect(() => {
    document.title = title ? `${title} · ${APP}` : APP
  }, [title])
}
