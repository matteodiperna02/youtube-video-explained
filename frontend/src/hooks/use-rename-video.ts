import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { ApiError } from '@/api/client'
import { useUpdateEntry } from '@/api/queries'

/** Renames a video of the history (empty: back to its YouTube title); a toast on errors. */
export function useRenameVideo() {
  const { t } = useTranslation()
  const update = useUpdateEntry()
  return (reportId: number, title: string) =>
    update.mutateAsync({ reportId, title: title.trim() || null }).catch((e: unknown) => {
      toast.error(e instanceof ApiError ? e.message : t('Something went wrong. Try again.'))
      throw e
    })
}
