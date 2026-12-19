BASE = {
    "english": "British English (spelling, vocabulary and idiom)",
    "item_types": {
        "detail": "spoken question, 2-3 short spoken choices, one right",
        "gap": "story sentence read aloud with one word replaced by 'blank', 2-3 spoken words to choose from",
        "order": "which happened first, two short choices",
        "sequence": "3 or 4 short event cards the child taps into place; key is the correct order joined with ' > '",
    },
    "_required_kinds": ["detail", "gap", "order", "sequence"],
}
LEVELS = {
    "R": (
        "Reception, about 4-5 years, listening only: words from early phonics and high-frequency lists, sentences under 8 words, one idea per sentence. An occasional harder word is fine; simple, common words are the aim.",
        {"max_paragraphs": 3, "max_sentences": 9, "max_words_per_choice": 4, "max_words_per_sentence": 7},
        0.85,
    ),
    "1": (
        "Year 1, about 5-6 years, listening only: familiar words, a few longer ones, sentences up to 10 words, one or two ideas per sentence. An occasional harder word is fine; simple, common words are the aim.",
        {"max_paragraphs": 3, "max_sentences": 12, "max_words_per_choice": 5, "max_words_per_sentence": 10},
        0.8,
    ),
    "2": (
        "Year 2, about 6-7 years, listening only: everyday words and some new ones the story explains, sentences up to 12 words, one or two ideas per sentence. An occasional harder word is fine.",
        {"max_paragraphs": 4, "max_sentences": 14, "max_words_per_choice": 6, "max_words_per_sentence": 12},
        0.75,
    ),
}
CLOSE = " Every character is one named or described character only: an animal that has a name is that name, not also a separate animal. Fictional characters only; no real people or children; British English."
WHERE = (
    " (1) at least two different things placed in, on, under or beside different places (for a 'where was it' question)"
)
COUNT = " (2) at least two different things counted, with different totals, said as numbers ('two eggs', 'three socks')"
CAUSE = " (3) at least two clear cause-and-effect pairs with different causes and different effects, each said with 'because' or 'so'"


B3, B4, B5, B6 = (
    "Early reading and number patterns",
    "Number to 20, measures, shapes and time",
    "Quarters, money, turns and the clock",
    "Telling the time to five minutes",
)
