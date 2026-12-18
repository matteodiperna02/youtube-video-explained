import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2, Lock, Mail, Monitor, Moon, Sun, Trash2, Upload } from 'lucide-react'
import { type ReactNode, useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { ApiError } from '@/api/client'
import { useChangePassword, useMe, useRemoveAvatar, useUploadAvatar } from '@/api/queries'
import { UserAvatar } from '@/components/UserAvatar'
import { Field, FieldError, PasswordInput, Segmented } from '@/components/forms'
import { Button } from '@/components/ui/button'
import { useDocumentTitle } from '@/hooks/use-document-title'
import { setLanguage } from '@/i18n'
import {
  type Language,
  LANGUAGES,
  type Theme,
  setPreferences,
  usePreferences,
} from '@/lib/preferences'

/** Same limit as the backend (app/services/avatars.py MAX_BYTES). */
export const AVATAR_MAX_BYTES = 5 * 1024 * 1024
const AVATAR_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']

function Card({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: ReactNode
}) {
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      className="grid gap-6 rounded-2xl border bg-card p-5 shadow-sm sm:p-6 md:grid-cols-[14rem_1fr]"
    >
      <div>
        <h2 id={id} className="font-semibold">
          {title}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  )
}

function ProfileCard() {
  const { t } = useTranslation()
  const me = useMe()
  const upload = useUploadAvatar()
  const remove = useRemoveAvatar()
  const [error, setError] = useState<string | null>(null)
  const inputId = useId()
  const user = me.data
  if (!user) return null
  const busy = upload.isPending || remove.isPending

  function choose(file: File | undefined) {
    if (!file) return
    setError(null)
    // Quick checks in the browser; the backend checks the picture again.
    if (!AVATAR_TYPES.includes(file.type))
      return setError(t('Use a PNG, JPEG, WebP or GIF picture.'))
    if (file.size > AVATAR_MAX_BYTES)
      return setError(t('The picture is too large: the limit is 5 MB.'))
    upload.mutate(file, {
      onSuccess: () => toast.success(t('Profile picture updated.')),
      onError: (e) => setError(e instanceof ApiError ? e.message : t('Request refused')),
    })
  }

  return (
    <Card title={t('Profile')} description={t('Only you see your picture.')}>
      <div className="flex flex-wrap items-center gap-5">
        <UserAvatar user={user} className="size-18 [&_[data-slot=avatar-fallback]]:text-2xl" />
        <div className="flex flex-wrap gap-2">
          {/* The real file field stays focusable; its label looks like a button. */}
          <input
            id={inputId}
            type="file"
            accept={AVATAR_TYPES.join(',')}
            className="peer sr-only"
            disabled={busy}
            aria-invalid={error ? true : undefined}
            aria-describedby={`${inputId}-help`}
            onChange={(e) => {
              choose(e.target.files?.[0])
              e.target.value = ''
            }}
          />
          <label
            htmlFor={inputId}
            className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border bg-background px-3.5 text-sm font-medium transition-colors hover:bg-muted peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50 peer-disabled:opacity-50"
          >
            {upload.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Upload className="size-4" />
            )}
            {t('Choose a picture')}
          </label>
          {user.avatar_url && (
            <Button
              variant="destructive"
              disabled={busy}
              onClick={() =>
                remove.mutate(undefined, {
                  onSuccess: () => toast.success(t('Profile picture removed.')),
                })
              }
            >
              <Trash2 />
              {t('Remove')}
            </Button>
          )}
        </div>
      </div>
      <p id={`${inputId}-help`} className="mt-3 text-xs text-muted-foreground">
        {t('PNG, JPEG, WebP or GIF, up to 5 MB. It is cropped to a square.')}
      </p>
      {error && (
        <div className="mt-2">
          <FieldError>{error}</FieldError>
        </div>
      )}
      <dl className="mt-6 flex items-center gap-2 border-t pt-4 text-sm">
        <dt className="flex items-center gap-1.5 text-muted-foreground">
          <Mail className="size-4" aria-hidden />
          {t('Email')}
        </dt>
        <dd className="truncate font-medium">{user.email}</dd>
      </dl>
    </Card>
  )
}

const passwordSchema = z
  .object({
    current_password: z.string().min(1, 'The current password is wrong.'),
    new_password: z
      .string()
      .min(8, 'The password must have at least 8 characters.')
      .max(128, 'The password must have at most 128 characters.'),
    new_password_confirm: z.string(),
  })
  .refine((v) => v.new_password === v.new_password_confirm, {
    path: ['new_password_confirm'],
    message: 'The two passwords do not match.',
  })
type PasswordValues = z.infer<typeof passwordSchema>

function PasswordCard() {
  const { t } = useTranslation()
  const change = useChangePassword()
  const form = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: '', new_password: '', new_password_confirm: '' },
  })
  const errors = form.formState.errors
  const message = (text?: string) => (text ? t(text) : undefined)

  const onSubmit = form.handleSubmit(({ current_password, new_password }) =>
    change.mutate(
      { current_password, new_password },
      {
        onSuccess: () => {
          form.reset()
          toast.success(t('Password updated. Other devices have been logged out.'))
        },
        onError: (error) => {
          if (
            error instanceof ApiError &&
            (error.field === 'current_password' || error.field === 'new_password')
          ) {
            form.setError(error.field, { message: error.message }, { shouldFocus: true })
          }
        },
      },
    ),
  )
  const formError =
    change.error && !(change.error instanceof ApiError && change.error.field)
      ? change.error instanceof ApiError
        ? change.error.message
        : t('Request refused')
      : null

  return (
    <Card
      title={t('Password')}
      description={t(
        'After the change, you stay logged in here and are logged out on other devices.',
      )}
    >
      <form onSubmit={onSubmit} noValidate className="grid max-w-sm gap-5">
        {formError && <FieldError>{formError}</FieldError>}
        <Field label={t('Current password')} error={message(errors.current_password?.message)}>
          {(props) => (
            <PasswordInput
              {...props}
              autoComplete="current-password"
              {...form.register('current_password')}
            />
          )}
        </Field>
        <Field
          label={t('New password')}
          help={t('At least 8 characters.')}
          error={message(errors.new_password?.message)}
        >
          {(props) => (
            <PasswordInput
              {...props}
              autoComplete="new-password"
              {...form.register('new_password')}
            />
          )}
        </Field>
        <Field
          label={t('Repeat the new password')}
          error={message(errors.new_password_confirm?.message)}
        >
          {(props) => (
            <PasswordInput
              {...props}
              autoComplete="new-password"
              {...form.register('new_password_confirm')}
            />
          )}
        </Field>
        <Button type="submit" className="w-fit" disabled={change.isPending}>
          {change.isPending ? <Loader2 className="animate-spin" /> : <Lock />}
          {t('Update password')}
        </Button>
      </form>
    </Card>
  )
}

function PreferencesCard() {
  const { t } = useTranslation()
  const { theme, language } = usePreferences()
  return (
    <Card title={t('Preferences')} description={t('Saved in this browser.')}>
      <div className="grid gap-6">
        <Segmented<Theme>
          legend={t('Appearance')}
          name="theme"
          value={theme}
          onChange={(value) => setPreferences({ theme: value })}
          options={[
            {
              value: 'system',
              label: (
                <>
                  <Monitor aria-hidden />
                  {t('System')}
                </>
              ),
            },
            {
              value: 'light',
              label: (
                <>
                  <Sun aria-hidden />
                  {t('Light')}
                </>
              ),
            },
            {
              value: 'dark',
              label: (
                <>
                  <Moon aria-hidden />
                  {t('Dark')}
                </>
              ),
            },
          ]}
        />
        <Segmented<Language>
          legend={t('Language of the interface')}
          name="language"
          value={language}
          onChange={setLanguage}
          options={(Object.keys(LANGUAGES) as Language[]).map((code) => ({
            value: code,
            label: LANGUAGES[code],
            lang: code,
          }))}
        />
      </div>
    </Card>
  )
}

export default function SettingsPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('Settings'))
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-semibold tracking-tight">{t('Settings')}</h1>
      <p className="mt-2 text-muted-foreground">
        {t('Your profile, your password and how the app looks.')}
      </p>
      <div className="mt-8 space-y-6">
        <ProfileCard />
        <PasswordCard />
        <PreferencesCard />
      </div>
    </div>
  )
}
