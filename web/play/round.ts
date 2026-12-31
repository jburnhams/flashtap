// The shapes a round is drawn from, the same for both players: Flashtap's server makes every round (src/flashtap/
// rounds.py) and the player's journeys carry them as made (src/flashtap/player/journey.py), so both read the schema
// the server's OpenAPI document generates (../src/api.generated.ts). What the schema cannot say is narrowed here.
import type { Schema } from '../src/api.generated'

export type Mode = Schema<'Mode'>
/** The kinds written out by hand: the lesson kinds are made one for each lesson skill (src/flashtap/lessonmodes.py), so they
 * are named by their pattern and share a label, a picture and a mock. */
export type Listed = Exclude<Mode, `lesson_${string}`>
/** The kinds a round can be of by hand: not Mixed, which only a setting names. */
export type Made = Exclude<Listed, 'mixed' | 'tap_beat'> // tap_beat is retired: no round of it is made
export const isLesson = (m: Mode): boolean => m.startsWith('lesson_')
export type Mechanic = Schema<'Mechanic'>
/** The mechanics answered by an arrangement (two taps or a drag, then Check); every other one is a tap. */
export const PLACE_MECHANICS: readonly Mechanic[] = ['give_n', 'sequence', 'match_pairs', 'sort']
/** One tile. `word` names it for a screen reader and is never printed: the tile would give the answer away. */
export type Option = Schema<'Option'>
export type Piece = Schema<'Piece'>
/** A place's answer: it must hold exactly `holds` pieces, all from `takes`. */
export type Place = Schema<'Place'>
/** A checked round, rebuilt exactly from (mode, version, choices, seed, level). A one-tap round has `options` with
 * exactly one right; a placing round has `pieces` and `places`. `mode` is the kind actually played, never Mixed (the
 * server's type is the whole enum). */
/** `mark`: part of the prompt to mark, from a template round's stimulus (`authored_choice`'s `highlight`). */
export type Round = Omit<Schema<'Round'>, 'mode'> & { mode: Exclude<Mode, 'mixed'>; mark?: string }
/** A pen recording as far as this file needs it: the player type-checks it without strata-react installed, so the
 * full `InkRecording` cannot be named here. */
export type Ink = { events: readonly unknown[] }
/** A round's first answer as both players send it: the tile tapped, where each piece was put, or a verifier check response. */
export type FirstAnswer = { option: string } | { placement: Record<string, string> } | { response: Record<string, unknown> }
/** Typed stimulus display payload for rounds with structured visual layouts. */
export type RoundDisplay = NonNullable<Round['display']>
export type TileGroup = Schema<'TileGroup'>
export type TakeAwayItem = Schema<'TakeAwayItem'>
/** A round built directly from a DB-backed `RoundTemplate`. */
export type TemplateRoundOut = Schema<'TemplateRoundOut'>
/** What a round reports once it ends; the rest of an attempt (who, which session, the round's own fields) comes from
 * the player that showed it. */
export type Answered = Pick<Schema<'AttemptIn'>, 'tries' | 'outcome' | 'presented_at' | 'answered_at'> & { first_answer: FirstAnswer; ink?: Ink; taps?: Taps }
/** How a round was tapped (src/flashtap/learners/taps.py): a small summary, times in ms from when it was shown. */
export type Taps = NonNullable<Schema<'AttemptIn'>['taps']>
/** A round's report, with whether its first answer was right by the round's own key (for a running score; the
 * server judges it again). */
export type OnAnswered = (a: Answered, right: boolean) => void
/** A face after a round: liked it, all right, did not like it. Never an answer. */
export type Face = 1 | 0 | -1
