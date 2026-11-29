from emostack.core.promptTemplate import promptTemplate
from emostack.senses.EmptySense import EmptySense


class Senses:
    """The channels through which the present reaches the being, and its knowledge of them. They
    stand first in every context the being answers from: what it hears, what it does not
    perceive, and how much it holds."""

    sightNow = None   # vision: callable() -> whether an image is in sight; set by the application

    def __init__(self, hearing, attentionAndMemory):
        self.hearing = hearing
        self.attentionAndMemory = attentionAndMemory
        self.emptySenses = [EmptySense(name) for name in EmptySense.all]

    @staticmethod
    def words():
        """The words of the senses, including the queries the engine's own searches are named by."""
        return promptTemplate.beside(__file__, "senses.prompt")

    def render(self):
        words = self.words()
        counts = self.attentionAndMemory
        if counts.stateWithheld:
            state = words.text("stateWithheld")
        elif counts.stateCount == 0:
            state = words.text("stateNothing")
        else:
            state = words.fill("stateEntries", COUNT=counts.stateCount)
        associations = (words.text("associationsNone") if counts.associationCount == 0
                        else words.fill("associationsSome", COUNT=counts.associationCount))
        memory = (words.text("memoryEmpty") if counts.memoryCount == 0
                  else words.fill("memoryHolds", COUNT=counts.memoryCount))
        searches = "".join(self._search(words, search) for search in counts.searches)
        from emostack.core.options import on
        seeing = Senses.sightNow() if Senses.sightNow is not None else ""   # vision: "sight" (what is in front of her) or "shown" (what someone shows her)
        line = "sightShown" if seeing == "shown" else "sightSeen"
        empty = "\n".join(words.text(line if seeing and sense.name == "sight" else sense.name) for sense in self.emptySenses)
        if on("sensesnothing"):   # test (Eliza, 22.11.2026): the absent senses said in one plain line
            empty = (words.text(line).rstrip("\n") + "\n  touch, smell and taste: nothing" if seeing
                     else "  sight, touch, smell and taste: nothing")
        if on("hearingonly"):   # Eliza, 28.11.2026: only what is heard (and what is seen, when something is in sight); the absent senses are not named at all
            empty = words.text(line).rstrip("\n") if seeing else ""
        text = words.fill(
            "senses",
            HEARING=words.fill(self.hearing.carries, PERSON=self.hearing.person),
            EMPTY=empty,
            STATE=state, ASSOCIATIONS=associations, MEMORY=memory, SEARCHES=searches)
        if on("hearingonly") and not seeing:
            text = text.replace("\n\n\n", "\n\n", 1)   # no empty line left where the absent senses stood
        if on("nosenses"):   # test (Eliza, 22.11.2026): no block of senses at all
            text = text[text.index("=== YOUR ATTENTION AND MEMORY"):]
        return text

    @staticmethod
    def _search(words, search):
        if search.found == 0 and search.ownThoughtsOnly > 0:
            result = words.text("searchOnlyThoughts")
        elif search.found == 0:
            result = words.text("searchNothing")
        else:
            result = words.fill("searchFound", COUNT=search.found)
        return words.fill("search", QUERY=str(search.query)[:80], RESULT=result)
