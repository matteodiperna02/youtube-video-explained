import type { User } from '@/api/client'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { cn } from '@/lib/utils'

/** The user's picture, or the first letter of the email. */
export function UserAvatar({ user, className }: { user: User; className?: string }) {
  return (
    <Avatar className={cn('size-8', className)}>
      {user.avatar_url && <AvatarImage src={user.avatar_url} alt="" />}
      <AvatarFallback className="bg-brand-soft font-medium text-brand">
        {user.email.slice(0, 1).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  )
}
