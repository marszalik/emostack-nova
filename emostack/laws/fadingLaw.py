import math


class fadingLaw:
    """A feeling's strength falls with the time since it was last felt, toward a floor and never
    to zero. Negative feelings fall faster than positive ones (Eliza, 29.11.2026): in people the unpleasant
    feeling tied to a memory fades faster than the pleasant one (fading affect bias, Walker and Skowronski),
    while what the hurt taught stays, and that is carried by the dispositions, which do not fade with time.
    negativeSlowdown multiplies the time constant for negative feelings: below 1 they fall faster.

        factor(t) = floor + (1 - floor) · exp(-t / tau)
    """

    day = 86400.0

    def __init__(self, floor=0.3, tauDays=3.0, negativeSlowdown=2.0 / 3.0):
        self.floor = float(floor)
        self.tauDays = float(tauDays)
        self.negativeSlowdown = float(negativeSlowdown)

    def factor(self, ageSeconds, valence):
        if ageSeconds <= 0:
            return 1.0
        tau = self.tauDays * self.day
        if valence < 0:
            tau *= self.negativeSlowdown
        return self.floor + (1.0 - self.floor) * math.exp(-ageSeconds / tau)

    def felt(self, intensity, ageSeconds, valence):
        return max(0.0, min(1.0, float(intensity) * self.factor(ageSeconds, valence)))
