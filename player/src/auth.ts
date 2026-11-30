// Sign-in (docs/player.md "Sign-in"): a nickname Flashtap made, and a password the learner's first sign-in sets
// (first claim, the owner's choice for a trial among people they know). The password is kept as a salted
// PBKDF2-SHA-256 hash at 50,000 iterations: the spike timed about 8 ms, inside the free plan's 10 ms of CPU a request,
// where 100,000 took 15 to 18 ms. A device then holds a signed cookie, so the hash is worked out once per sign-in.

const ITERATIONS = 50_000
/** Failed sign-ins allowed per nickname in `WINDOW_MS` before the next is refused: with a guessable nickname the
 * password is the only guard. */
export const MOST_FAILURES = 5
export const WINDOW_MS = 15 * 60_000
export const MIN_PASSWORD = 4 // short enough for a child to type, long enough not to be a single key
const enc = new TextEncoder()

const b64 = (bytes: ArrayBuffer | Uint8Array) => btoa(String.fromCharCode(...new Uint8Array(bytes)))
const unb64 = (text: string) => Uint8Array.from(atob(text), c => c.charCodeAt(0))
const b64url = (bytes: ArrayBuffer) => b64(bytes).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

async function derive(password: string, salt: Uint8Array, iterations: number): Promise<ArrayBuffer> {
  const key = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits'])
  return crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations }, key, 256)
}

/** A password as kept: `pbkdf2-sha256$<iterations>$<salt>$<hash>`, so the iterations can change without a reset. */
export async function hashPassword(password: string): Promise<string> {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  return ['pbkdf2-sha256', ITERATIONS, b64(salt), b64(await derive(password, salt, ITERATIONS))].join('$')
}

/** Whether `password` is the one `kept` was made from, compared in constant time. */
export async function checkPassword(password: string, kept: string): Promise<boolean> {
  const [scheme, iterations, salt, hash] = kept.split('$')
  if (scheme !== 'pbkdf2-sha256' || !hash) return false
  const got = new Uint8Array(await derive(password, unb64(salt), Number(iterations)))
  const want = unb64(hash)
  if (got.length !== want.length) return false
  let diff = 0
  for (let i = 0; i < got.length; i++) diff |= got[i] ^ want[i]
  return diff === 0
}

/** The nickname as signed in with, and as Flashtap compares them: spaces collapsed, case ignored. */
export const nickKey = (nickname: string) => nickname.split(/\s+/).filter(Boolean).join(' ').toLowerCase()

async function sign(secret: string, text: string): Promise<string> {
  const key = await crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  return b64url(await crypto.subtle.sign('HMAC', key, enc.encode(text)))
}

export const COOKIE = 'flashtap_player'
const DAYS = 60

/** Which password a cookie was made under: a cleared or changed password signs every device out. */
const tagOf = (password: string) => (password.split('$')[3] ?? '').slice(0, 12).replace(/[^A-Za-z0-9]/g, '')

/** A cookie that says this device signed in as `learner` under `password` (its kept hash), until it expires. */
export async function cookieFor(secret: string, learner: string, password: string, now = Date.now()): Promise<string> {
  const value = `${learner}.${now + DAYS * 86_400_000}.${tagOf(password)}`
  return `${COOKIE}=${value}.${await sign(secret, value)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${DAYS * 86_400}`
}

export const signedOut = `${COOKIE}=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0`

/** The learner a request's cookie names, if it is signed, not expired and made under `passwordOf(learner)`. */
export async function cookieLearner(
  secret: string,
  header: string | null,
  passwordOf: (learner: string) => Promise<string | null>,
  now = Date.now(),
): Promise<string | null> {
  const raw = header?.split(/;\s*/).find(c => c.startsWith(`${COOKIE}=`))?.slice(COOKIE.length + 1)
  const parts = raw?.split('.')
  if (parts?.length !== 4) return null
  const [learner, expires, tag, sig] = parts
  if ((await sign(secret, `${learner}.${expires}.${tag}`)) !== sig || Number(expires) < now) return null
  const password = await passwordOf(learner)
  return password !== null && tagOf(password) === tag ? learner : null
}
