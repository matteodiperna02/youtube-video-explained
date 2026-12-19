import type { Analysis, HistoryItem, Project, Quota, Report, User } from '@/api/client'

export const VIDEO_ID = 'dQw4w9WgXcQ'

export const user: User = { id: 1, email: 'ada@example.com', avatar_url: null }

export const quota: Quota = { daily_limit: 20, remaining_today: 18, max_video_seconds: 3 * 3600 }

export const report: Report = {
  video: {
    id: VIDEO_ID,
    url: `https://www.youtube.com/watch?v=${VIDEO_ID}`,
    title: 'How the immune system remembers',
    channel: 'Science channel',
    description: null,
    duration_seconds: 1122,
    published_at: null,
    thumbnail_url: `https://i.ytimg.com/vi/${VIDEO_ID}/hqdefault.jpg`,
  },
  summary: {
    language: 'it',
    tldr: 'Le cellule della memoria ricordano le infezioni.',
    key_points: ['Primo punto', 'Secondo punto'],
    sections: [
      { title: 'Due linee di difesa', start_seconds: 0, content: 'Contenuto uno.' },
      { title: 'Le cellule della memoria', start_seconds: 255, content: 'Contenuto due.' },
    ],
    conclusions: 'I vaccini funzionano.',
  },
  meta: {
    transcript_language: 'it',
    transcript_auto_generated: true,
    low_speech: false,
    metadata_source: 'oembed',
    model: 'gpt-5.4-mini',
    prompt_version: 'v4',
    input_tokens: 1000,
    output_tokens: 300,
    cost_usd: 0.001,
    created_at: '2026-12-18T10:00:00+00:00',
  },
}

export const historyItem = (overrides: Partial<HistoryItem> = {}): HistoryItem => ({
  report_id: 7,
  youtube_id: VIDEO_ID,
  title: report.video.title,
  channel: report.video.channel ?? null,
  thumbnail_url: null,
  duration_seconds: 1122,
  language: 'it',
  requested_at: '2026-12-18T10:00:00Z',
  is_favorite: false,
  original_title: report.video.title,
  project_id: null,
  ...overrides,
})

export const project = (overrides: Partial<Project> = {}): Project => ({
  id: 3,
  name: 'Biology',
  created_at: '2026-12-19T10:00:00Z',
  report_count: 0,
  ...overrides,
})

export const job = (overrides: Partial<Analysis> = {}): Analysis => ({
  job_id: 'job-1',
  status: 'queued',
  youtube_id: VIDEO_ID,
  language: 'it',
  from_cache: false,
  report_id: null,
  error: null,
  created_at: new Date().toISOString(),
  updated_at: null,
  report: null,
  ...overrides,
})

export const errorBody = (code: string, message: string, field: string | null = null) => ({
  error: { code, message, field },
})
