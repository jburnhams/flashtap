import { describe, expect, it } from 'vitest'
import { checkPassword, COOKIE, cookieFor, cookieLearner, hashPassword, nickKey } from '../src/auth'

const SECRET = 'a test secret, not a real one'
const cookieOf = (setCookie: string) => setCookie.split(';')[0]

describe('sign-in', () => {
  it('keeps a salted hash and checks a password against it', async () => {
    const kept = await hashPassword('fox1')
    expect(kept).toMatch(/^pbkdf2-sha256\$50000\$/)
    expect(kept).not.toContain('fox1')
    expect(await hashPassword('fox1')).not.toBe(kept) // salted
    expect(await checkPassword('fox1', kept)).toBe(true)
    expect(await checkPassword('fox2', kept)).toBe(false)
    expect(await checkPassword('fox1', 'md5$1$x$y')).toBe(false)
  })

  it('compares nicknames as Flashtap does: spaces collapsed, case ignored', () => {
    expect(nickKey('  Little   Fox ')).toBe('little fox')
  })

  it('signs a cookie for a learner that a changed password, a forged signature or its expiry undoes', async () => {
    const kept = await hashPassword('fox1')
    const header = cookieOf(await cookieFor(SECRET, 'f0f0f0f0', kept, 1_000))
    expect(header.startsWith(`${COOKIE}=f0f0f0f0.`)).toBe(true)
    const as = (password: string | null) => async () => password
    expect(await cookieLearner(SECRET, `other=1; ${header}`, as(kept), 2_000)).toBe('f0f0f0f0')
    expect(await cookieLearner(SECRET, header, as(await hashPassword('fox1')), 2_000)).toBeNull() // set again
    expect(await cookieLearner(SECRET, header, as(null), 2_000)).toBeNull() // cleared
    expect(await cookieLearner('another secret', header, as(kept), 2_000)).toBeNull()
    expect(await cookieLearner(SECRET, header.replace('f0f0f0f0', 'f1f1f1f1'), as(kept), 2_000)).toBeNull()
    expect(await cookieLearner(SECRET, header, as(kept), 1_000 + 61 * 86_400_000)).toBeNull()
    expect(await cookieLearner(SECRET, null, as(kept))).toBeNull()
    expect(await cookieLearner(SECRET, `${COOKIE}=nonsense`, as(kept))).toBeNull()
  })
})
