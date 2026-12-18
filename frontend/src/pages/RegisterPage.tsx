import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'

import { ApiError } from '@/api/client'
import { useRegister } from '@/api/queries'
import { AuthCard } from '@/components/AuthCard'
import { Field, FieldError, PasswordInput } from '@/components/forms'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useDocumentTitle } from '@/hooks/use-document-title'

// Same rules as the backend (app/services/accounts.py); the backend checks them again.
const schema = z
  .object({
    email: z
      .string()
      .trim()
      .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, 'Invalid email address.')
      .max(254),
    password: z
      .string()
      .min(8, 'The password must have at least 8 characters.')
      .max(128, 'The password must have at most 128 characters.'),
    password_confirm: z.string(),
  })
  .refine((v) => v.password === v.password_confirm, {
    path: ['password_confirm'],
    message: 'The two passwords do not match.',
  })
type Values = z.infer<typeof schema>

export default function RegisterPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const register = useRegister()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '', password_confirm: '' },
  })
  const errors = form.formState.errors
  useDocumentTitle(t('Sign up'))

  const onSubmit = form.handleSubmit(({ email, password }) =>
    register.mutate(
      { email, password },
      {
        onSuccess: () => navigate('/?welcome=1', { replace: true }),
        onError: (error) => {
          // The API names the wrong field: the message goes under it.
          if (
            error instanceof ApiError &&
            (error.field === 'email' || error.field === 'password')
          ) {
            form.setError(error.field, { message: error.message }, { shouldFocus: true })
          }
        },
      },
    ),
  )
  const formError =
    register.error && !(register.error instanceof ApiError && register.error.field)
      ? register.error instanceof ApiError
        ? register.error.message
        : t('Request refused')
      : null
  const message = (text?: string) => (text ? t(text) : undefined)

  return (
    <AuthCard
      title={t('Create your account')}
      subtitle={t('Only an email and a password. Your analyzed videos stay in your history.')}
      footer={
        <>
          {t('Already have an account?')}{' '}
          <Link
            to="/login"
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            {t('Log in')}
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {formError && <FieldError>{formError}</FieldError>}
        <Field label={t('Email')} error={message(errors.email?.message)}>
          {(props) => (
            <Input
              {...props}
              type="email"
              autoComplete="email"
              autoFocus
              maxLength={254}
              {...form.register('email')}
            />
          )}
        </Field>
        <Field
          label={t('Password')}
          help={t('At least 8 characters.')}
          error={message(errors.password?.message)}
        >
          {(props) => (
            <PasswordInput {...props} autoComplete="new-password" {...form.register('password')} />
          )}
        </Field>
        <Field label={t('Repeat the password')} error={message(errors.password_confirm?.message)}>
          {(props) => (
            <PasswordInput
              {...props}
              autoComplete="new-password"
              {...form.register('password_confirm')}
            />
          )}
        </Field>
        <Button type="submit" size="lg" className="w-full" disabled={register.isPending}>
          {register.isPending && <Loader2 className="animate-spin" />}
          {t('Create account')}
        </Button>
      </form>
    </AuthCard>
  )
}
