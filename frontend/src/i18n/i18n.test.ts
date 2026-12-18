import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import it_ from './it.json'
import { extractKeys } from './keys'

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return name === 'ui' || name === 'test' ? [] : sources(path)
    return /\.tsx?$/.test(name) && !name.includes('.test.') ? [readFileSync(path, 'utf8')] : []
  })
}

const keys = extractKeys(sources(join(import.meta.dirname, '..')))
const italian: Record<string, string> = it_

describe('Italian translation', () => {
  it('finds the texts of the interface', () => {
    expect(keys.size).toBeGreaterThan(100)
    expect(keys).toContain('Log in')
    expect(keys).toContain('The two passwords do not match.') // zod message
  })

  it('translates every text of the interface', () => {
    const missing = [...keys].filter((key) => !italian[key])
    expect(missing, 'add them to src/i18n/it.json').toEqual([])
  })

  it('has no translation that the code no longer uses', () => {
    const unused = Object.keys(italian).filter((key) => !keys.has(key))
    expect(unused, 'remove them from src/i18n/it.json').toEqual([])
  })

  it('keeps the same placeholders in both languages', () => {
    const placeholders = (text: string) =>
      [...text.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]).sort()
    for (const [key, value] of Object.entries(italian)) {
      expect(placeholders(value), key).toEqual(placeholders(key))
    }
  })
})
