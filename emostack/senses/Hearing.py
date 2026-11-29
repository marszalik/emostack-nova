class Hearing:
    """What hearing carries now: a person's words, an arrival, a departure."""

    WORDS = "hearingWords"
    ARRIVAL = "hearingArrival"
    DEPARTURE = "hearingDeparture"
    WAKING = "hearingWaking"              # the present
    FALLING_ASLEEP = "hearingFallingAsleep"
    QUIET = "hearingQuiet"                # the present: a thought, someone beside and silent
    QUIET_ALONE = "hearingQuietAlone"     # the present: a thought, nobody there

    def __init__(self, carries, person):
        self.carries = carries
        self.person = person
