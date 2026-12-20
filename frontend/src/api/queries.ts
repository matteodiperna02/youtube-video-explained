/**
 * Server state: one hook per API call, cached and shared by TanStack Query.
 *
 * A 401 anywhere means the session ended: the current user becomes `null`, and
 * `RequireAuth` sends the visitor to the login page with `next` set to where they were.
 */
import {
  MutationCache,
  QueryCache,
  QueryClient,
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useCallback } from 'react'
import { useNavigate } from 'react-router'

import {
  type Analysis,
  type Analytics,
  ApiError,
  type HistoryItem,
  type Project,
  type Quota,
  type Report,
  type User,
  api,
  unwrap,
} from './client'

export const keys = {
  me: ['me'] as const,
  quota: ['quota'] as const,
  limits: ['limits'] as const,
  history: (search: string, limit: number, projectId?: number) =>
    ['history', { search, limit, projectId }] as const,
  historyAll: ['history'] as const,
  entry: (reportId: number) => ['entry', reportId] as const,
  entryAll: ['entry'] as const,
  projects: ['projects'] as const,
  analytics: (period: AnalyticsPeriod) => ['analytics', period] as const,
  report: (id: number) => ['report', id] as const,
  job: (id: string) => ['job', id] as const,
}

/** Recent videos of the sidebar. */
export const RECENT_LIMIT = 8
/** The job page asks for news every 2 seconds while the analysis runs. */
export const JOB_POLL_MS = 2000

export function createQueryClient() {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError: (error) => sessionEnded(client, error) }),
    mutationCache: new MutationCache({ onError: (error) => sessionEnded(client, error) }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      },
    },
  })
  return client
}

function sessionEnded(client: QueryClient, error: unknown) {
  if (error instanceof ApiError && error.status === 401) client.setQueryData(keys.me, null)
}

// --- Queries ---------------------------------------------------------------------

export function useMe() {
  return useQuery({
    queryKey: keys.me,
    queryFn: async (): Promise<User | null> => {
      const result = await api.GET('/api/auth/me')
      if (result.response.status === 401) return null
      return unwrap(result)
    },
    staleTime: 5 * 60_000,
  })
}

export function useLimits() {
  return useQuery({
    queryKey: keys.limits,
    queryFn: async () => unwrap(await api.GET('/api/limits')),
    staleTime: Infinity,
  })
}

export function useQuota() {
  return useQuery({
    queryKey: keys.quota,
    queryFn: async (): Promise<Quota> => unwrap(await api.GET('/api/analyses/quota')),
  })
}

export function useHistory(search = '', limit = 50, projectId?: number) {
  return useQuery({
    queryKey: keys.history(search, limit, projectId),
    queryFn: async (): Promise<HistoryItem[]> => {
      const query = {
        limit,
        ...(search ? { search } : {}),
        ...(projectId ? { project_id: projectId } : {}),
      }
      return unwrap(await api.GET('/api/history', { params: { query } })).items
    },
    placeholderData: keepPreviousData, // keep the list on screen while the search changes
    enabled: projectId === undefined || projectId > 0,
  })
}

export function useReport(id: number) {
  return useQuery({
    queryKey: keys.report(id),
    queryFn: async (): Promise<Report> =>
      unwrap(
        await api.GET('/api/history/{report_id}', {
          params: { path: { report_id: id }, query: { format: 'json' } },
        }),
      ) as Report,
    staleTime: Infinity, // a report never changes
    enabled: id > 0,
  })
}

/** The user's entry of a report: the name they gave it and its project (TODO item 7). */
export function useEntry(reportId: number) {
  return useQuery({
    queryKey: keys.entry(reportId),
    queryFn: async (): Promise<HistoryItem> =>
      unwrap(
        await api.GET('/api/history/{report_id}/entry', {
          params: { path: { report_id: reportId } },
        }),
      ),
    enabled: reportId > 0,
  })
}

export function useProjects() {
  return useQuery({
    queryKey: keys.projects,
    queryFn: async (): Promise<Project[]> => unwrap(await api.GET('/api/projects')).items,
  })
}

export type AnalyticsPeriod = '7' | '30' | '90' | 'all'

/** The user's analytics (TODO item 5), days counted in the browser's time zone. */
export function useAnalytics(period: AnalyticsPeriod) {
  return useQuery({
    queryKey: keys.analytics(period),
    queryFn: async (): Promise<Analytics> => {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone
      return unwrap(await api.GET('/api/analytics', { params: { query: { period, tz } } }))
    },
    staleTime: 0, // new analyses change it: fresh numbers at every visit
    placeholderData: keepPreviousData, // the old period stays while the new one loads
  })
}

export async function fetchReportMarkdown(id: number): Promise<string> {
  const result = await api.GET('/api/history/{report_id}', {
    params: { path: { report_id: id }, query: { format: 'md' } },
    parseAs: 'text',
  })
  return unwrap(result) as unknown as string
}

export function isActive(status: Analysis['status']) {
  return status === 'queued' || status === 'running'
}

export function useJob(id: string) {
  return useQuery({
    queryKey: keys.job(id),
    queryFn: async (): Promise<Analysis> =>
      unwrap(await api.GET('/api/analyses/{job_id}', { params: { path: { job_id: id } } })),
    // Only real states: polled while the job runs, never an invented percentage.
    refetchInterval: (query) =>
      query.state.data && !isActive(query.state.data.status) ? false : JOB_POLL_MS,
    refetchIntervalInBackground: true,
    staleTime: 0,
  })
}

// --- Mutations -------------------------------------------------------------------

export interface Credentials {
  email: string
  password: string
}

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (body: Credentials) => unwrap(await api.POST('/api/auth/login', { body })),
    onSuccess: (user) => {
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
      client.setQueryData(keys.me, user)
    },
  })
}

export function useRegister() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (body: Credentials) => unwrap(await api.POST('/api/auth/register', { body })),
    onSuccess: (user) => {
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
      client.setQueryData(keys.me, user)
    },
  })
}

/** Logs out and lands on the landing page (`/`), from any page, also when the call fails.
 * The navigation is here, not in a `mutate()` callback: the account menu that starts the
 * logout unmounts as soon as the user is `null`, and TanStack Query drops the callbacks of
 * an unmounted component (the user stayed on a private page and `RequireAuth` sent them to
 * the login). Navigating before clearing the session, in the same tick, means the next
 * render already has `/` and no user: no flash of the login page. */
export function useLogout() {
  const client = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: async () => {
      unwrap(await api.POST('/api/auth/logout'))
    },
    onSettled: async () => {
      // Leave the private page first, rendered at once (`flushSync`): if it were still
      // on screen when `me` becomes null, its guard would send to /login?next=….
      await navigate('/', { replace: true, flushSync: true })
      // `me` is kept and set to null (not `clear()`): pages watching it, such as the one
      // at `/`, must see the change. Everything else of the previous user is removed.
      client.setQueryData(keys.me, null)
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    },
  })
}

export function useAnalyze() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (body: { url: string; language: 'it' | 'en' }) =>
      unwrap(await api.POST('/api/analyses', { body })),
    onSuccess: (analysis) => {
      void client.invalidateQueries({ queryKey: keys.quota })
      if (analysis.from_cache) void client.invalidateQueries({ queryKey: keys.historyAll })
      if (analysis.job_id) client.setQueryData(keys.job(analysis.job_id), analysis)
    },
  })
}

export function useForgetReport() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (id: number) => {
      unwrap(await api.DELETE('/api/history/{report_id}', { params: { path: { report_id: id } } }))
      return id
    },
    onSuccess: (id) => {
      client.removeQueries({ queryKey: keys.report(id) })
      client.removeQueries({ queryKey: keys.entry(id) })
      void client.invalidateQueries({ queryKey: keys.historyAll })
      void client.invalidateQueries({ queryKey: keys.projects }) // the counts
    },
  })
}

/** After a rename, a move or a project change: lists, entries and project counts. */
function refreshLibrary(client: QueryClient) {
  void client.invalidateQueries({ queryKey: keys.historyAll })
  void client.invalidateQueries({ queryKey: keys.entryAll })
  void client.invalidateQueries({ queryKey: keys.projects })
}

/** Rename a video (`title`; null or empty: its YouTube title) or move it to a project
 * (`project_id`; null: no project). Only the fields given change. */
export function useUpdateEntry() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({
      reportId,
      ...body
    }: {
      reportId: number
      title?: string | null
      project_id?: number | null
    }) =>
      unwrap(
        await api.PATCH('/api/history/{report_id}', {
          params: { path: { report_id: reportId } },
          body,
        }),
      ),
    onSuccess: (entry) => {
      client.setQueryData(keys.entry(entry.report_id), entry)
      refreshLibrary(client)
    },
  })
}

export function useCreateProject() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (name: string) => unwrap(await api.POST('/api/projects', { body: { name } })),
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.projects }),
  })
}

export function useRenameProject() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) =>
      unwrap(
        await api.PATCH('/api/projects/{project_id}', {
          params: { path: { project_id: id } },
          body: { name },
        }),
      ),
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.projects }),
  })
}

export function useDeleteProject() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (id: number) => {
      unwrap(
        await api.DELETE('/api/projects/{project_id}', { params: { path: { project_id: id } } }),
      )
      return id
    },
    onSuccess: () => refreshLibrary(client),
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: async (body: { current_password: string; new_password: string }) => {
      unwrap(await api.POST('/api/account/password', { body }))
    },
  })
}

export function useUploadAvatar() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData()
      form.append('avatar', file)
      // openapi-fetch sends FormData as it is: the browser sets the multipart boundary.
      return unwrap(
        await api.PUT('/api/account/avatar', { body: form as unknown as { avatar: string } }),
      )
    },
    onSuccess: (user) => client.setQueryData(keys.me, user),
  })
}

export function useRemoveAvatar() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => unwrap(await api.DELETE('/api/account/avatar')),
    onSuccess: (user) => client.setQueryData(keys.me, user),
  })
}

// When a job finishes, the history (sidebar "Recent") and the quota change.
export function useJobFinished() {
  const client = useQueryClient()
  return useCallback(() => {
    void client.invalidateQueries({ queryKey: keys.historyAll })
    void client.invalidateQueries({ queryKey: keys.quota })
  }, [client])
}
