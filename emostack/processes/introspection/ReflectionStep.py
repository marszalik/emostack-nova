class ReflectionStep:
    """What one moment of thinking produced: the thought, how it felt, the entry it deepens and
    what follows from it."""

    def __init__(self, thought, feeling, conclusion, valence, intensity, reinforcesId, action, follows=None):
        self.thought = thought
        self.feeling = feeling
        self.conclusion = conclusion
        self.valence = valence
        self.intensity = intensity
        self.reinforcesId = reinforcesId
        self.action = action
        self.follows = follows   # the present: a construct that follows, apart from where the mind goes next
