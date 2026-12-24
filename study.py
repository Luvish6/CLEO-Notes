"""Deterministic practice from literal excerpts in the user's saved sources."""
import hashlib
import random
import re

from intelligence import STOP, excerpts

WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)


def source_words(text):
    return [match for match in WORD.finditer(text) if match[0].casefold() not in STOP]


def questions(sources):
    lexicon = {}
    candidates = []
    seen = set()
    for source in sources:
        for sentence in excerpts(source["text"][:4000])[:10]:
            normalized = sentence.casefold()
            if normalized in seen or not 28 <= len(sentence) <= 360:
                continue
            seen.add(normalized)
            words = source_words(sentence)
            if len(words) < 3:
                continue
            candidates.append((source, sentence, words))
            for word in words:
                lexicon.setdefault(word[0].casefold(), word[0])
    cards = []
    for source, sentence, words in candidates:
        # Repeated words elsewhere in the prompt would disclose the answer.
        counts = {}
        for word in WORD.finditer(sentence):
            key = word[0].casefold()
            counts[key] = counts.get(key, 0) + 1
        unique = [word for word in words if counts[word[0].casefold()] == 1]
        if not unique:
            continue
        blank = max(unique, key=lambda word:len(word[0]))
        answer = blank[0]
        prompt = sentence[:blank.start()] + "____" + sentence[blank.end():]
        identity = f"{source['id']}\x1f{source.get('page')}\x1f{sentence}"
        identifier = hashlib.sha256(identity.encode()).hexdigest()[:24]
        rng = random.Random(identifier)
        distractors = [word for key, word in lexicon.items() if key not in counts]
        options = [answer, *rng.sample(distractors, 3)] if len(distractors) >= 3 else []
        rng.shuffle(options)
        cards.append({"id":identifier, "prompt":prompt, "options":options, "answer":answer,
                      "citation":{"id":source["id"], "title":source["title"], "page":source.get("page"), "excerpt":sentence}})
        if len(cards) == 16:
            break
    return cards
