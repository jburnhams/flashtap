import type { Meta, StoryObj } from '@storybook/react-vite'
import { storyAnswerRound, storyHeardRound, storyFirstRound, storyWhoRound, storyTrueFalseRound, storyGapRound, storyOrdinalRound, storyCountRound, storyOrderRound, storyRouteRound, thSoundRound, sameThRound, readErRound, erWordForPictureRound, whichGroupRound, oddStartRound, ooSoundRound, sameStartRound, sameOoRound, matchNumberRound, framesAndNumbersRound, howManyMoreRound, frameForNumberRound, frameNeedsRound, orderSizesRound, sortInTwoRound, nextLongerRound, longOrShortRound, nextBreak, nextEnd, nextError, quickLookGoes, quickLookStays, readClock, stationClock, howLongDigits, twentyFourWords, nameHalf, halfCount, moreOrSame, addMissing, countGroups, wordToNumber, robotTalk, oddRhyme, soundsPicture, wordForPicture, missingWord, sameSound, howManyCubes, whichBalance, howFull, nameCoin, morePence, nameShape3d, nameTurn, tallyCountRound, pictogramMostRound, pictogramReadRound, tensOnesRound, numberLineRound, jumpsRound, rulerRound, thermometerRound, sameShapeRound, coinTilesRound, arrayTilesRound, groupsOfTwoRound, shortSumsRound, squaresRound, whichSquareRound, blocksRound, tableRound, takeAwaySevenRound, emptyGroupRound, groupsOfRound, arrayRound, particleRound, daylightRound, globeRound, circuitRound, keyRound, foodWebRound, sentenceRound, blocksForNumberRound, lineForNumberRound, tallyForNumberRound, signRound, whichTrueRound, sumGapRound, tenMoreRound, signWordsRound, makeBalanceRound, gapFilledRound, tenApartRound, countNoneRound, emptyPlateRound, fullPlateRound, twoPartsRound, fiveAndRound, sameNumberGroupRound, emptyFrameRound, whichBondRound, fiveFrameRound, sameOrMoreRound, whatNextRound, payExactlyRound, missingInPatternRound, coinsTotalRound, oppositeOfRound, oppositeHeardRound, roundError, roundFor, storyQuestionRound, roundLoading, roundUnreachable, addGameDie, scatteredCount, circleOfDots, lineToCount, quickLookFive, whichIsPink, oddEvenLightBulbs, matchingHeard } from '../src/mocks/handlers'
import { FOX } from '../src/mocks/learners'
import { LookCount, WatchFirst } from '../play'
import { AppAt } from './app-at'

/** Earlier stories in the same browser keep rounds (src/reserve.ts): a story of the server away starts with none. */
const forgetKept = () => window.localStorage.clear()

const meta = {
  title: 'Screens/Play',
  render: () => <AppAt route="/" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

export const Matching: Story = {}
/** A story's question (docs/stories.md): a sentence for the prompt and a sentence on each tile. The text is sized to its tile and
 * the prompt to the screen, on a phone and wide, light and dark (the visual suite shoots each). */
export const StoryQuestion: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyQuestionRound) }
export const StoryQuestionPhone: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyQuestionRound), tags: ['visual-phone'] }
/** Matching from the third step: the word is only heard, so a speaker stands where its picture was (0.64.0). */
export const MatchingHeard: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(matchingHeard) }
/** Find the number (0.67.0): the pictures to count at the first steps, and later only a speaker. */
export const FindTheNumber: Story = { render: () => <AppAt route="/?mode=find_number" /> }
export const Colours: Story = { render: () => <AppAt route="/?mode=colours" /> }
export const Shapes: Story = { render: () => <AppAt route="/?mode=shapes" /> }
export const Letters: Story = { render: () => <AppAt route="/?mode=letters" /> }
/** Play inside another app's frame (a video player's break): no nav, rounds chosen for the learner in the link. */
export const Break: Story = { render: () => <AppAt route={`/break?learner=${FOX}`} /> }
export const Counting: Story = { render: () => <AppAt route="/?mode=counting" /> }
/** The worked example before a learner's first round of a placing kind, as it opens. */
/** Held before its first move, so the shot does not depend on when it is taken. */
export const WatchFirstExample: Story = { render: () => <div className="p-4"><WatchFirst who="" mechanic="sort" stepMs={1e9} onDone={() => {}} /></div> }
export const Missing: Story = { render: () => <AppAt route="/?mode=missing" /> }
export const CountingScattered: Story = { render: () => <AppAt route="/?mode=counting" />, beforeEach: ({ msw }) => msw.use(scatteredCount) }
export const CountingScatteredPhone: Story = { render: () => <AppAt route="/?mode=counting" />, beforeEach: ({ msw }) => msw.use(scatteredCount), tags: ['visual-phone'] }
export const CountingInALine: Story = { render: () => <AppAt route="/?mode=counting" />, beforeEach: ({ msw }) => msw.use(lineToCount) }
export const CountingDotsInACircle: Story = { render: () => <AppAt route="/?mode=counting" />, beforeEach: ({ msw }) => msw.use(circleOfDots) }
/** A quick look while its pictures show (held on screen for the shot), and after they have gone, with its one look
 * again. Its 3-2-1 is left out (`LookCount` 0), so the shot does not depend on when it is taken. */
const quickLook = () => <LookCount.Provider value={0}><AppAt route="/?mode=quick_look" /></LookCount.Provider>
export const QuickLook: Story = { render: quickLook, beforeEach: ({ msw }) => msw.use(quickLookStays) }
/** A touch screen, and a voice that finishes at once, so the board opens and each tile has its speaker: no picture leaves
 * its tile for it (the owner, 2027-01-01). A mouse hears a tile by coming over it, and has no speakers. */
const touched: NonNullable<Story['beforeEach']> = ({ msw }) => {
  msw.use(whichIsPink)
  const { matchMedia } = window
  const { speak } = window.speechSynthesis
  window.matchMedia = query => (query === '(hover: hover)' ? { ...matchMedia.call(window, query), matches: false } : matchMedia.call(window, query))
  window.speechSynthesis.speak = said => { setTimeout(() => said.dispatchEvent(new Event('end'))) }
  return () => { window.matchMedia = matchMedia; window.speechSynthesis.speak = speak }
}
export const PicturesWithSpeakers: Story = { render: () => <AppAt route="/?mode=matching" />, beforeEach: touched }
export const PicturesWithSpeakersPhone: Story = { ...PicturesWithSpeakers, tags: ['visual-phone'] }
/** The most a quick look shows: each as large as one alone would be. */
export const QuickLookFive: Story = { render: quickLook, beforeEach: ({ msw }) => msw.use(quickLookFive) }
export const QuickLookFivePhone: Story = { ...QuickLookFive, tags: ['visual-phone'] }
export const QuickLookGone: Story = { render: quickLook, beforeEach: ({ msw }) => msw.use(quickLookGoes) }
export const Listen: Story = { render: () => <AppAt route="/?mode=listen" /> }
export const GiveANumber: Story = { render: () => <AppAt route="/?mode=give" /> }
export const Order: Story = { render: () => <AppAt route="/?mode=order" /> }
export const Capitals: Story = { render: () => <AppAt route="/?mode=capitals" /> }
export const SortBySound: Story = { render: () => <AppAt route="/?mode=sort_sounds" /> }
/** A sound on its own is said (from its clip, or described by the browser), never printed: the speaker stands for it. */
export const Sounds: Story = { render: () => <AppAt route="/?mode=sounds" /> }
// Days and months (0.32.0): a day is a word on its tile, the longest (Wednesday) the widest
export const DaysInOrder: Story = { render: () => <AppAt route="/?mode=days" /> }
export const DaysInOrderPhone: Story = { render: () => <AppAt route="/?mode=days" />, tags: ['visual-phone'] }
export const MissingDay: Story = { render: () => <AppAt route="/?mode=missing_day" /> }
export const Tomorrow: Story = { render: () => <AppAt route="/?mode=tomorrow" /> }
export const TomorrowPhone: Story = { render: () => <AppAt route="/?mode=tomorrow" />, tags: ['visual-phone'] }
/** Clocks (0.33.0): hear a time and tap its clock; on a phone; and the other way, a clock to read. */
/** Find it on the map (0.98.0): regions drawn as one picture, each a button named for a screen reader, never named on the map. */
export const FindTheCountry: Story = { render: () => <AppAt route="/?mode=find_country" /> }
export const FindTheCountryPhone: Story = { render: () => <AppAt route="/?mode=find_country" />, tags: ['visual-phone'] }
export const FindTheContinent: Story = { render: () => <AppAt route="/?mode=find_continent" /> }
export const SeasonsInARing: Story = { render: () => <AppAt route="/?mode=seasons_ring" /> }
export const SeasonsInARingPhone: Story = { render: () => <AppAt route="/?mode=seasons_ring" />, tags: ['visual-phone'] }
/** Charts the learner builds (0.100.0): a tally, and a pictogram of two things. */
export const MakeATally: Story = { render: () => <AppAt route="/?mode=make_tally" /> }
export const MakeAPictogram: Story = { render: () => <AppAt route="/?mode=make_pictogram" /> }
export const MakeAPictogramPhone: Story = { render: () => <AppAt route="/?mode=make_pictogram" />, tags: ['visual-phone'] }
export const SteerTheRobot: Story = { render: () => <AppAt route="/?mode=steer_robot" /> }
export const WhereDoesTheRobotEndUp: Story = { render: () => <AppAt route="/?mode=robot_ends" /> }
export const MakeItMatch: Story = { render: () => <AppAt route="/?mode=make_mirror" /> }
export const MixTwoPaints: Story = { render: () => <AppAt route="/?mode=mix_colours" /> }
export const MixTwoPaintsPhone: Story = { render: () => <AppAt route="/?mode=mix_colours" />, tags: ['visual-phone'] }
export const WillItFloat: Story = { render: () => <AppAt route="/?mode=predict_float" /> }
export const WhichSoundIsHigher: Story = { render: () => <AppAt route="/?mode=hear_higher" /> }
export const CopyTheRhythm: Story = { render: () => <AppAt route="/?mode=copy_rhythm" /> }
export const LifeCycle: Story = { render: () => <AppAt route="/?mode=life_ring" /> }
export const ClockHours: Story = { render: () => <AppAt route="/?mode=clock_hours" /> }
export const ClockHoursPhone: Story = { render: () => <AppAt route="/?mode=clock_hours" />, tags: ['visual-phone'] }
export const WhatTime: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(readClock) }
/** Telling the time in full (0.34.0): a clock whose hands are set, then checked; on a phone; a station clock to set. */
export const SetTheClock: Story = { render: () => <AppAt route="/?mode=set_hours" /> }
export const SetTheClockPhone: Story = { render: () => <AppAt route="/?mode=set_hours" />, tags: ['visual-phone'] }
export const SetStationClock: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(stationClock) }
/** Digital and analogue both ways, to the minute, later, how long (two clocks), facts, the day, 24-hour, Roman. */
export const DigitalClock: Story = { render: () => <AppAt route="/?mode=clock_digits" /> }
export const ToTheMinute: Story = { render: () => <AppAt route="/?mode=clock_minutes" /> }
export const Later: Story = { render: () => <AppAt route="/?mode=later" /> }
export const HowLong: Story = { render: () => <AppAt route="/?mode=how_long" /> }
export const HowLongPhone: Story = { render: () => <AppAt route="/?mode=how_long" />, tags: ['visual-phone'] }
export const HowLongDigital: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(howLongDigits) }
export const TimeFacts: Story = { render: () => <AppAt route="/?mode=time_facts" /> }
export const PartsOfTheDay: Story = { render: () => <AppAt route="/?mode=day_parts" /> }
export const TheDayInOrder: Story = { render: () => <AppAt route="/?mode=day_order" /> }
export const TwentyFourHour: Story = { render: () => <AppAt route="/?mode=twenty_four" /> }
export const TwentyFourHourInWords: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(twentyFourWords) }
export const RomanNumerals: Story = { render: () => <AppAt route="/?mode=roman_clock" /> }
/** Halves and quarters (0.35.0): shapes cut into parts, equal or not; half of a pile on a plate; fair shares; and the
 * other way, the part shaded named in words and half of an amount counted. */
export const FindTheHalf: Story = { render: () => <AppAt route="/?mode=halves" /> }
export const FindTheHalfPhone: Story = { render: () => <AppAt route="/?mode=halves" />, tags: ['visual-phone'] }
export const FindTheQuarter: Story = { render: () => <AppAt route="/?mode=quarters" /> }
export const HalfOf: Story = { render: () => <AppAt route="/?mode=half_of" /> }
export const ShareFairly: Story = { render: () => <AppAt route="/?mode=fair_share" /> }
export const ShareFairlyPhone: Story = { render: () => <AppAt route="/?mode=fair_share" />, tags: ['visual-phone'] }
export const WhatPartIsShaded: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(nameHalf) }
export const HalfOfHowMany: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(halfCount) }
/** More and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0): pictures to count at first, the
 * spread-out trap in More or fewer, and the other way, two kinds compared and a number sentence with a gap. */
export const MoreOrFewer: Story = { render: () => <AppAt route="/?mode=more_fewer" /> }
export const MoreOrFewerPhone: Story = { render: () => <AppAt route="/?mode=more_fewer" />, tags: ['visual-phone'] }
export const BondsToTen: Story = { render: () => <AppAt route="/?mode=bonds_10" /> }
export const BondsToTenPhone: Story = { render: () => <AppAt route="/?mode=bonds_10" />, tags: ['visual-phone'] }
export const Doubles: Story = { render: () => <AppAt route="/?mode=doubles" /> }
export const OddOrEven: Story = { render: () => <AppAt route="/?mode=odd_even" /> }
export const Add: Story = { render: () => <AppAt route="/?mode=add" /> }
export const TakeAway: Story = { render: () => <AppAt route="/?mode=take_away" /> }
export const MoreFewerOrTheSame: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(moreOrSame) }
export const MissingNumberAdd: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(addMissing) }
export const AddWithGameDice: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(addGameDie) }
export const OddOrEvenWithLightBulbs: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(oddEvenLightBulbs) }
/** Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0): a run past 20 with the ten missing, a run in 2s,
 * a number's word beside its -ty twin; and the other way, groups counted in steps and a word read. */
export const CountOn: Story = { render: () => <AppAt route="/?mode=count_on" /> }
export const CountInSteps: Story = { render: () => <AppAt route="/?mode=count_steps" /> }
export const NumberWords: Story = { render: () => <AppAt route="/?mode=number_words" /> }
export const NumberWordsPhone: Story = { render: () => <AppAt route="/?mode=number_words" />, tags: ['visual-phone'] }
export const CountTheGroups: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(countGroups) }
export const CountTheGroupsPhone: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(countGroups), tags: ['visual-phone'] }
export const WordToNumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(wordToNumber) }
/** Hearing and reading words (0.42.0): sounds to blend, a rhyme, sounds to count, a word to read, a tricky word heard;
 * and the other way, a robot's sounds checked, the odd one out, the picture with so many sounds, a picture's word and
 * a tricky word missing from a sentence. */
export const SoundTalk: Story = { render: () => <AppAt route="/?mode=sound_talk" /> }
export const Rhyme: Story = { render: () => <AppAt route="/?mode=rhyme" /> }
export const CountTheSounds: Story = { render: () => <AppAt route="/?mode=count_sounds" /> }
export const ReadTheWord: Story = { render: () => <AppAt route="/?mode=read_word" /> }
export const ReadTheWordPhone: Story = { render: () => <AppAt route="/?mode=read_word" />, tags: ['visual-phone'] }
export const TrickyWords: Story = { render: () => <AppAt route="/?mode=tricky_words" /> }
export const RobotTalk: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(robotTalk) }
export const OddOneOut: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(oddRhyme) }
export const SoundsToPicture: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(soundsPicture) }
export const WordForThePicture: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(wordForPicture) }
export const MissingWord: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(missingWord) }
export const MissingWordPhone: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(missingWord), tags: ['visual-phone'] }
/** Measures, money, 3-D shapes and turns (0.44.0): things drawn to size, a balance, glasses of water, coins drawn to
 * scale, 3-D shapes and an arrow turning; and the other way, cubes counted, a balance found, a glass, a coin, a shape and
 * a turn named and amounts heard. */
export const LongerAndTaller: Story = { render: () => <AppAt route="/?mode=longer" /> }
export const Heavier: Story = { render: () => <AppAt route="/?mode=heavier" /> }
export const HeavierPhone: Story = { render: () => <AppAt route="/?mode=heavier" />, tags: ['visual-phone'] }
export const FullAndEmpty: Story = { render: () => <AppAt route="/?mode=fuller" /> }
export const FindTheCoin: Story = { render: () => <AppAt route="/?mode=find_coin" /> }
export const FindTheCoinPhone: Story = { render: () => <AppAt route="/?mode=find_coin" />, tags: ['visual-phone'] }
export const WorthMore: Story = { render: () => <AppAt route="/?mode=worth_more" /> }
export const Shapes3d: Story = { render: () => <AppAt route="/?mode=shapes_3d" /> }
export const Turns: Story = { render: () => <AppAt route="/?mode=turns" /> }
export const TurnsPhone: Story = { render: () => <AppAt route="/?mode=turns" />, tags: ['visual-phone'] }
export const HowManyCubes: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(howManyCubes) }
export const WhichBalance: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whichBalance) }
export const HowFull: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(howFull) }
export const NameCoin: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(nameCoin) }
export const MorePence: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(morePence) }
export const NameShape3d: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(nameShape3d) }
export const NameTurn: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(nameTurn) }

// Tallies, pictograms, tens and ones, number lines and equal groups (0.57.0), and three held-out forms with drawn tiles.
export const TallyCount: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tallyCountRound) }
export const WhichHasTheMost: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(pictogramMostRound) }
export const ReadThePictogram: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(pictogramReadRound) }
export const TensAndOnes: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tensOnesRound) }
export const NumberLine: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(numberLineRound) }
export const JumpsOnALine: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(jumpsRound) }
export const RibbonOnARuler: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(rulerRound) }
export const ReadAThermometer: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(thermometerRound) }
export const ReadABlockDiagram: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(blocksRound) }
export const ReadATable: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tableRound) }
/** Seven with some crossed out were one tall column, and everything was drawn tiny to fit it. */
export const TakeAwayFromSeven: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(takeAwaySevenRound) }
/** A group with nothing in it is as big a box as the others. */
export const AnEmptyGroup: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(emptyGroupRound) }
export const SameShapeAnotherSize: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameShapeRound) }
export const CoinsOnTiles: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(coinTilesRound) }
export const ArraysOnTiles: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(arrayTilesRound) }
export const GroupsOfTwoInBoxes: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(groupsOfTwoRound) }
export const ShortSumsOnTiles: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(shortSumsRound) }
export const TapASquare: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(squaresRound) }
export const WhichSquare: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whichSquareRound) }
export const WhichSquarePhone: Story = { ...WhichSquare, tags: ['visual-phone'] }
export const GroupsOf: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(groupsOfRound) }
export const BuildASentence: Story = { render: () => <AppAt route="/?mode=order" />, beforeEach: ({ msw }) => msw.use(sentenceRound) }
export const ParticlesInABox: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(particleRound) }
export const DaylightOnTheEarth: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(daylightRound) }
export const DaylightOnTheEarthPhone: Story = { ...DaylightOnTheEarth, tags: ['visual-phone'] }
export const DotOnTheGlobe: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(globeRound) }
export const DotOnTheGlobePhone: Story = { ...DotOnTheGlobe, tags: ['visual-phone'] }
export const ACircuit: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(circuitRound) }
export const ACircuitPhone: Story = { ...ACircuit, tags: ['visual-phone'] }
export const ASortingKey: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(keyRound) }
export const ASortingKeyPhone: Story = { ...ASortingKey, tags: ['visual-phone'] }
export const AFoodWeb: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(foodWebRound) }
export const AFoodWebPhone: Story = { ...AFoodWeb, tags: ['visual-phone'] }
export const ArrayOfDots: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(arrayRound) }
export const BlocksForANumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(blocksForNumberRound) }
export const LineForANumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(lineForNumberRound) }
export const TallyForANumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tallyForNumberRound) }

// Signs, equals, the missing number and ten more or less (0.58.0), and their held-out forms.
export const WhichSign: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(signRound) }
export const WhichIsTrue: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whichTrueRound) }
export const MissingInASum: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sumGapRound) }
export const TenMoreTenLess: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tenMoreRound) }
export const SignFromWords: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(signWordsRound) }
export const MakeItBalance: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(makeBalanceRound) }
export const FillTheGap: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(gapFilledRound) }
export const TenApart: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(tenApartRound) }
// The early number kinds (0.58.0): zero, two parts, five and some more, the same number laid out two ways.
export const HowManyEvenNone: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(countNoneRound) }
export const HowManyOnAnEmptyPlate: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(emptyPlateRound) }
export const HowManyOnAPlate: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(fullPlateRound) }
export const TwoParts: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(twoPartsRound) }
export const FiveAndSomeMore: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(fiveAndRound) }
export const SameNumberSpreadOut: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameNumberGroupRound) }
export const FindTheEmptyOne: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(emptyFrameRound) }
export const WhichBond: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whichBondRound) }
export const WhichFrame: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(fiveFrameRound) }
export const SameOrMore: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameOrMoreRound) }
// Repeating patterns and paying with coins (0.58.0).
export const WhatComesNext: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whatNextRound) }
export const PayExactly: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(payExactlyRound) }
export const MissingInAPattern: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(missingInPatternRound) }
export const HowMuchAreTheCoins: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(coinsTotalRound) }
// Opposites (0.58.0): a spoken word and pictures.
export const OppositeOf: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(oppositeOfRound) }
export const OppositeFromTheWord: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(oppositeHeardRound) }
/** Same first sound (0.44.0): the picture named and its first sound said before the pictures to choose from show. */
export const SameFirstSound: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameSound) }
/** A learner chosen in Who is playing: each round is recorded for them. */
export const PlayingAsFox: Story = { render: () => <AppAt route={`/?mode=mixed&learner=${FOX}`} /> }
/** Chosen for them: the adaptive engine picks each round for the learner and says why, for the grown-up. */
export const ChosenForFox: Story = { render: () => <AppAt route={`/?mode=next&learner=${FOX}`} /> }
/** Chosen for them needs to know who is playing. */
export const ChosenForNobody: Story = { render: () => <AppAt route="/?mode=next" /> }
export const BreakOffered: Story = { render: () => <AppAt route={`/?mode=next&learner=${FOX}`} />, beforeEach: ({ msw }) => msw.use(nextBreak) }
export const SessionOver: Story = { render: () => <AppAt route={`/?mode=next&learner=${FOX}`} />, beforeEach: ({ msw }) => msw.use(nextEnd) }
/** The engine cannot be reached and no round of the kinds it chose is kept on this device. */
export const ChosenServerAway: Story = { render: () => <AppAt route={`/?mode=next&learner=${FOX}`} />, beforeEach: ({ msw }) => { forgetKept(); msw.use(nextError) } }
/** The server cannot be reached: a round the device kept earlier is played, and the line under it says so. */
export const KeptRound: Story = {
  render: () => <AppAt route={`/?mode=counting&learner=${FOX}`} />,
  beforeEach: ({ msw }) => {
    msw.use(roundUnreachable)
    // Two of the same: when the learners arrive after the first round was asked for, the change of who is playing
    // asks again (PlayScreen's Game), and a second take must not find the reserve empty and fail the shot.
    const kept = { ...roundFor('counting'), seed: 9000 }
    window.localStorage.setItem('flashtap:reserve:counting', JSON.stringify([kept, kept]))
    return () => window.localStorage.removeItem('flashtap:reserve:counting')
  },
}
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(roundLoading) }
/** The server answered 503 and no round is kept on this device. */
export const ServerError: Story = { beforeEach: ({ msw }) => { forgetKept(); msw.use(roundError) } }
export const Phone: Story = { tags: ['visual-phone'] }
/** Put in order by length and Sort in two (0.64.0): pieces that are drawn ribbons, to move; and the two held-out forms. */
export const PutInOrderByLength: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(orderSizesRound) }
export const SortInTwo: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sortInTwoRound) }
export const NextLonger: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(nextLongerRound) }
export const LongOrShort: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(longOrShortRound) }
export const MatchTheNumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(matchNumberRound) }
export const FramesAndNumbers: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(framesAndNumbersRound) }
export const HowManyMore: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(howManyMoreRound) }
export const FrameForThisNumber: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(frameForNumberRound) }
export const FrameThatNeedsMore: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(frameNeedsRound) }
export const OddOneOutByStart: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(oddStartRound) }
export const LongOrShortOo: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(ooSoundRound) }
export const SameStart: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameStartRound) }
export const SameOo: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameOoRound) }
export const WhichGroup: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(whichGroupRound) }
export const ReadTheErWord: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(readErRound) }
export const BreathyOrVoicedTh: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(thSoundRound) }
export const HearAStoryAndAnswer: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyAnswerRound) }
export const HeardInTheStory: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyHeardRound) }
export const WhichCameFirst: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyFirstRound) }
export const WhoDidIt: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyWhoRound) }
export const TrueOrFalseStory: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyTrueFalseRound) }
export const FillTheStoryGap: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyGapRound) }
export const SecondOrThird: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyOrdinalRound) }
export const HowManyInTheStory: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyCountRound) }
export const StoryInOrder: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyOrderRound) }
export const WhereTheStoryWent: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(storyRouteRound) }
export const SameTh: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(sameThRound) }
export const ErWordForThePicture: Story = { render: () => <AppAt route="/" />, beforeEach: ({ msw }) => msw.use(erWordForPictureRound) }
