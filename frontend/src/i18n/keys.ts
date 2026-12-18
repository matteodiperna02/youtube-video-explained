/**
 * Every text the code passes to `t(...)`, found in the source files, plus the messages
 * of the zod form schemas (translated with `t` when shown): used by the test that checks
 * it.json translates all of them.
 */
const T_CALL = /(?:\bt\(|\.(?:min|max|regex)\([^,()]+,|\bmessage:)\s*(['"`])((?:\\.|(?!\1).)*?)\1/gs

export function extractKeys(sources: string[]): Set<string> {
  const keys = new Set<string>()
  for (const source of sources) {
    for (const match of source.matchAll(T_CALL)) {
      if (match[1] === '`' && match[2].includes('${')) continue // dynamic: not a key
      keys.add(match[2].replace(/\\(['"`\\])/g, '$1'))
    }
  }
  return keys
}
