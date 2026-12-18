import type { ReactNode } from 'react'

import { LogoMark } from '@/components/Logo'

export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string
  subtitle: string
  children: ReactNode
  footer: ReactNode
}) {
  return (
    <div className="flex justify-center px-4 py-12 sm:py-20">
      <div className="w-full max-w-sm">
        <LogoMark className="mx-auto size-10" />
        <h1 className="mt-6 text-center text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 text-center text-sm text-muted-foreground">{subtitle}</p>
        <div className="mt-8 rounded-2xl border bg-card p-6 shadow-sm">{children}</div>
        <p className="mt-6 text-center text-sm text-muted-foreground">{footer}</p>
      </div>
    </div>
  )
}
