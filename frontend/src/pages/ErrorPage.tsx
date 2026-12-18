import { ArrowLeft, SearchX, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, isRouteErrorResponse, useRouteError } from 'react-router'

import { Button } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/use-document-title'

export function MessagePage({
  title,
  message,
  icon = 'missing',
}: {
  title: string
  message: string
  icon?: 'missing' | 'error'
}) {
  const { t } = useTranslation()
  useDocumentTitle(title)
  const Icon = icon === 'missing' ? SearchX : TriangleAlert
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-4 py-24 text-center">
      <div className="mb-5 flex size-12 items-center justify-center rounded-full bg-muted">
        <Icon className="size-6 text-muted-foreground" aria-hidden />
      </div>
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 text-muted-foreground">{message}</p>
      <Button asChild variant="outline" className="mt-8">
        <Link to="/">
          <ArrowLeft />
          {t('Back to the home page')}
        </Link>
      </Button>
    </div>
  )
}

export function NotFoundPage() {
  const { t } = useTranslation()
  return <MessagePage title={t('Page not found')} message={t('This page does not exist.')} />
}

/** Route error boundary: a friendly page, never a stack trace. */
export function RouteErrorPage() {
  const { t } = useTranslation()
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  console.error(error)
  return (
    <MessagePage
      icon="error"
      title={t('Something went wrong')}
      message={t('The page could not be shown. Reload it, or try again in a minute.')}
    />
  )
}
