import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { ApiError } from '@/api/client'
import { useLogin } from '@/api/queries'
import { AuthCard } from '@/components/AuthCard'
import { Field, FieldError, PasswordInput } from '@/components/forms'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { safeNext } from '@/lib/safe-next'

const schema = z.object({
  email: z.string().trim().min(1, 'Invalid email address.').max(254),
  password: z.string().min(1, 'Enter your password.').max(1024),
})
type Values = z.infer<typeof schema>

export default function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const login = useLogin()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '' },
  })
  const errors = form.formState.errors
  useDocumentTitle(t('Log in'))

  const onSubmit = form.handleSubmit((values) =>
    login.mutate(values, {
      onSuccess: () => navigate(next, { replace: true }),
      onError: () => form.resetField('password', { keepError: false }),
    }),
  )
  // One message for both fields: saying which one is wrong would reveal who has an account.
  const serverError =
    login.error instanceof ApiError
      ? login.error.message
      : login.error
        ? t('Request refused')
        : null

  return (
    <AuthCard
      title={t('Log in')}
      subtitle={t('Welcome back: your reports are waiting in your history.')}
      footer={
        <>
          {t('No account yet?')}{' '}
          <Link
            to="/register"
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            {t('Sign up')}
          </Link>
          {t(', it takes a minute.')}
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {serverError && <FieldError id="form-error">{serverError}</FieldError>}
        <Field label={t('Email')} error={errors.email && t(errors.email.message ?? '')}>
          {(props) => (
            <Input
              {...props}
              type="email"
              autoComplete="email"
              autoFocus
              maxLength={254}
              aria-invalid={props['aria-invalid'] ?? (serverError ? true : undefined)}
              {...form.register('email')}
            />
          )}
        </Field>
        <Field label={t('Password')} error={errors.password && t(errors.password.message ?? '')}>
          {(props) => (
            <PasswordInput
              {...props}
              autoComplete="current-password"
              aria-invalid={props['aria-invalid'] ?? (serverError ? true : undefined)}
              {...form.register('password')}
            />
          )}
        </Field>
        <Button type="submit" size="lg" className="w-full" disabled={login.isPending}>
          {login.isPending && <Loader2 className="animate-spin" />}
          {t('Log in')}
        </Button>
      </form>
    </AuthCard>
  )
}
