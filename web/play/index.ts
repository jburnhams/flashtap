// The shared play UI (docs/player.md): how a round is drawn and answered, said and gone round, the same in Flashtap and
// in the Flashtap player, whose browser page is a second build of this web app. Nothing here reads Flashtap's API: a
// player gives it rounds (`RoundSource`), clips (`ProvideVoice`) and talk (`ProvideTalk`).
export { Board, CueMark, ForCue, type Cue, LookCount, NextAfter, pickMarks, PLAY_AREA, pictureNode, RoundSkeleton, Say, Settle, SETTLE_MS } from './Board'
export { FitScreen } from './FitScreen'
export { Rounds, type Played, type RoundSource } from './Rounds'
export { TemplateBoard, templateRoundToRound, type TemplateBoardProps, type TemplateCheckResult } from './TemplateBoard'
export { PLACE_MECHANICS, type Answered, type Face, type FirstAnswer, type Mechanic, type Mode, type OnAnswered, type Option, type Piece, type Place, type Round, type RoundDisplay, type TakeAwayItem, type TemplateRoundOut, type TileGroup } from './round'
export { FIXED, ProvideTalk, resetTalk, talkOf, useTalk, type Pools, type Talk } from './talk'
export { LANG, partsOf, ProvideVoice, segments, useVoice, type Clips, type Voice } from './voice'
export { Demonstrate, EXAMPLES, NEEDS_DEMO, STEP_MS, WatchFirst } from './WatchFirst'
