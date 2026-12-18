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

import {
  type Analysis,
  ApiError,
  type HistoryItem,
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
  history: (search: string, limit: number) => ['history', { search, limit }] as const,
  historyAll: ['history'] as const,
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

export function useHistory(search = '', limit = 50) {
  return useQuery({
    queryKey: keys.history(search, limit),
    queryFn: async (): Promise<HistoryItem[]> => {
      const query = { limit, ...(search ? { search } : {}) }
      return unwrap(await api.GET('/api/history', { params: { query } })).items
    },
    placeholderData: keepPreviousData, // keep the list on screen while the search changes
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

export function useLogout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      unwrap(await api.POST('/api/auth/logout'))
    },
    onSettled: () => {
      client.clear() // nothing of the previous user stays in memory
      client.setQueryData(keys.me, null)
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
      void client.invalidateQueries({ queryKey: keys.historyAll })
    },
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
