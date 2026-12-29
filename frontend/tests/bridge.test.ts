// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { allowed } from '../vite.config'

describe('local API bridge Phase 2 routes', () => {
  it('allows local intent and workflow draft requests', () => {
    expect(allowed('POST', '/v1/assistant/resolve')).toBe(true)
    expect(allowed('POST', '/v1/workflows/draft')).toBe(true)
  })

  it('does not broaden the allowlist to unrelated routes', () => {
    expect(allowed('POST', '/v1/assistant/other')).toBe(false)
    expect(allowed('GET', '/v1/assistant/resolve')).toBe(false)
    expect(allowed('POST', '/v1/workflows/draft/extra')).toBe(false)
  })
})
