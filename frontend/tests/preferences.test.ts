import { describe, expect, it } from 'vitest'
import { preferences, searchConsentNeeded, webSearchAllowed, webSearchConsentMessage } from '../src/assistant'

describe('web search consent', () => {
  it('starts off and asks before a likely search', () => {
    const p = preferences({})
    expect(p.webSearch).toBe(false)
    expect(p.webSearchChoice).toBe('unknown')
    expect(webSearchAllowed(p)).toBe(false)
    expect(searchConsentNeeded(p, 'What is the capital of Morocco?')).toBe(true)
    expect(searchConsentNeeded(p, 'Hello')).toBe(false)
    expect(searchConsentNeeded(p, 'Search for pine trees', true)).toBe(true)
  })

  it('preserves saved choices', () => {
    const allowed = preferences({ webSearch: true })
    expect(allowed.webSearchChoice).toBe('granted')
    expect(webSearchAllowed(allowed)).toBe(true)
    const denied = preferences({ webSearch: false })
    expect(denied.webSearchChoice).toBe('denied')
    expect(webSearchAllowed(denied)).toBe(false)
    expect(searchConsentNeeded(denied, 'What is the capital of Morocco?')).toBe(false)
  })

  it('never allows local-only or private-draft searches', () => {
    const p = preferences({ webSearch: true, webSearchChoice: 'granted' })
    expect(webSearchAllowed({ ...p, localOnly: true })).toBe(false)
    expect(webSearchAllowed(p, true)).toBe(false)
    expect(searchConsentNeeded({ ...p, webSearchChoice: 'unknown' }, 'What is this?', false, true)).toBe(false)
  })

  it('explains the DuckDuckGo consent boundary', () => {
    expect(webSearchConsentMessage).toContain('DuckDuckGo')
    expect(webSearchConsentMessage).toContain('Chat history, saved memories, attachments and private drafts are not included')
  })
})
