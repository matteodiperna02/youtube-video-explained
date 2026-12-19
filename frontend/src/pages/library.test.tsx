/** Sidebar divider (TODO item 6); rename, delete and projects (TODO item 7). */
import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import { errorBody, historyItem, project, report } from '@/test/fixtures'
import { location, renderApp } from '@/test/render'
import { server } from '@/test/server'

const recent = () => screen.findByRole('region', { name: 'Recent' })

describe('sidebar', () => {
  it('has a line above "Recent" and one above "Projects"', async () => {
    const { container } = renderApp('/history')
    const section = await recent()
    const separators = container.querySelectorAll('aside [data-slot="separator"]')
    expect(separators.length).toBe(2)
    expect(section.previousElementSibling).toBe(separators[1])
    expect(screen.getByRole('region', { name: 'Projects' }).previousElementSibling).toBe(
      separators[0],
    )
  })

  it('renames a video in place: Enter saves, the new name is shown', async () => {
    let sent: unknown
    let title = report.video.title
    server.use(
      http.get('*/api/history', () => HttpResponse.json({ items: [historyItem({ title })] })),
      http.patch('*/api/history/7', async ({ request }) => {
        sent = await request.json()
        title = 'My immune notes'
        return HttpResponse.json(historyItem({ title }))
      }),
    )
    const { user } = renderApp('/history')
    const list = await recent()
    await user.click(within(list).getByRole('button', { name: 'Rename' }))
    const input = within(list).getByRole('textbox', { name: 'Video name' })
    expect(input).toHaveValue(report.video.title)
    await user.clear(input)
    await user.type(input, 'My immune notes{Enter}')
    expect(sent).toEqual({ title: 'My immune notes' })
    expect(await within(list).findByRole('link', { name: 'My immune notes' })).toBeInTheDocument()
  })

  it('Escape cancels a rename without saving', async () => {
    let saved = false
    server.use(
      http.patch('*/api/history/7', () => {
        saved = true
        return HttpResponse.json(historyItem())
      }),
    )
    const { user } = renderApp('/history')
    const list = await recent()
    await user.click(within(list).getByRole('button', { name: 'Rename' }))
    await user.type(within(list).getByRole('textbox'), ' changed{Escape}')
    expect(within(list).getByRole('link', { name: report.video.title })).toBeInTheDocument()
    expect(saved).toBe(false)
  })

  it('deletes a video after a confirmation and leaves its report page', async () => {
    let deleted = false
    server.use(
      http.get('*/api/history/7', () => HttpResponse.json(report)),
      http.delete('*/api/history/7', () => {
        deleted = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user, router } = renderApp('/reports/7')
    const list = await recent()
    await user.click(within(list).getByRole('button', { name: 'Delete' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent(`Delete “${report.video.title}”?`)
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(deleted).toBe(true))
    await waitFor(() => expect(location(router)).toBe('/history'))
    expect(await screen.findByText('Removed from your history.')).toBeInTheDocument()
  })

  it('moves a video to a project from the folder menu', async () => {
    let sent: unknown
    server.use(
      http.get('*/api/projects', () => HttpResponse.json({ items: [project()] })),
      http.patch('*/api/history/7', async ({ request }) => {
        sent = await request.json()
        return HttpResponse.json(historyItem({ project_id: 3 }))
      }),
    )
    const { user } = renderApp('/history')
    const list = await recent()
    await user.click(within(list).getByRole('button', { name: 'Move to a project' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Biology' }))
    await waitFor(() => expect(sent).toEqual({ project_id: 3 }))
    expect(await screen.findByText('Moved to “Biology”.')).toBeInTheDocument()
  })

  it('creates a project and opens it; a taken name is shown under the field', async () => {
    let calls = 0
    server.use(
      http.post('*/api/projects', async ({ request }) => {
        calls += 1
        const { name } = (await request.json()) as { name: string }
        if (calls === 1) {
          return HttpResponse.json(
            errorBody('project_name_taken', 'You already have a project with this name.', 'name'),
            { status: 409 },
          )
        }
        return HttpResponse.json(project({ name }), { status: 201 })
      }),
      http.get('*/api/projects', () =>
        HttpResponse.json({ items: calls > 1 ? [project({ name: 'Physics' })] : [] }),
      ),
    )
    const { user, router } = renderApp('/history')
    const projects = await screen.findByRole('region', { name: 'Projects' })
    await user.click(within(projects).getByRole('button', { name: 'New project' }))
    const dialog = await screen.findByRole('alertdialog')
    await user.type(within(dialog).getByRole('textbox', { name: 'Project name' }), 'Physics')
    await user.click(within(dialog).getByRole('button', { name: 'Create' }))
    expect(
      await within(dialog).findByText('You already have a project with this name.'),
    ).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Create' }))
    await waitFor(() => expect(location(router)).toBe('/projects/3'))
    expect(await screen.findByText('Project “Physics” created.')).toBeInTheDocument()
  })
})

describe('project page', () => {
  it('lists its videos; renames and deletes the project', async () => {
    let asked: string | null = null
    let renamed: unknown
    let deleted = false
    server.use(
      http.get('*/api/projects', () =>
        HttpResponse.json({ items: [project({ report_count: 1 })] }),
      ),
      http.get('*/api/history', ({ request }) => {
        asked = new URL(request.url).searchParams.get('project_id')
        return HttpResponse.json({ items: [historyItem({ project_id: 3 })] })
      }),
      http.patch('*/api/projects/3', async ({ request }) => {
        renamed = await request.json()
        return HttpResponse.json(project({ name: 'Immunology' }))
      }),
      http.delete('*/api/projects/3', () => {
        deleted = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user, router } = renderApp('/projects/3')
    expect(await screen.findByRole('heading', { level: 1, name: /Biology/ })).toBeInTheDocument()
    expect(screen.getByText('1 video')).toBeInTheDocument()
    const main = screen.getByRole('main')
    expect(within(main).getByText(report.video.title)).toBeInTheDocument()
    await waitFor(() => expect(asked).toBe('3'))

    await user.click(screen.getByRole('button', { name: 'Rename the project' }))
    const input = screen.getByRole('textbox', { name: 'Project name' })
    await user.clear(input)
    await user.type(input, 'Immunology{Enter}')
    expect(renamed).toEqual({ name: 'Immunology' })

    await user.click(screen.getByRole('button', { name: 'Delete the project' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('Its videos are not deleted: they stay in your history.')
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(deleted).toBe(true))
    await waitFor(() => expect(location(router)).toBe('/history'))
  })

  it('an empty project explains how to add videos', async () => {
    server.use(
      http.get('*/api/projects', () => HttpResponse.json({ items: [project()] })),
      http.get('*/api/history', () => HttpResponse.json({ items: [] })),
    )
    renderApp('/projects/3')
    expect(await screen.findByText('This project is empty.')).toBeInTheDocument()
  })

  it('an unknown project is a not-found page', async () => {
    renderApp('/projects/99')
    expect(await screen.findByText('This project is not in your account.')).toBeInTheDocument()
  })
})

describe('report page', () => {
  it('shows the name the user gave, the YouTube title and the project', async () => {
    server.use(
      http.get('*/api/history/7', () => HttpResponse.json(report)),
      http.get('*/api/history/7/entry', () =>
        HttpResponse.json(historyItem({ title: 'My immune notes', project_id: 3 })),
      ),
      http.get('*/api/projects', () => HttpResponse.json({ items: [project()] })),
    )
    renderApp('/reports/7')
    expect(
      await screen.findByRole('heading', { level: 1, name: 'My immune notes' }),
    ).toBeInTheDocument()
    expect(screen.getByText(`On YouTube: ${report.video.title}`)).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Biology' })).toHaveAttribute(
      'href',
      '/projects/3',
    )
  })
})
