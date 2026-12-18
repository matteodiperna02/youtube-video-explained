import { useMe } from '@/api/queries'
import { PageSpinner } from '@/components/RequireAuth'
import HomePage from '@/pages/HomePage'
import LandingPage from '@/pages/LandingPage'

/** `/`: the product page for visitors, the analysis form for logged-in users. */
export function HomeRoute() {
  const me = useMe()
  if (me.isPending) return <PageSpinner />
  return me.data ? <HomePage /> : <LandingPage />
}
