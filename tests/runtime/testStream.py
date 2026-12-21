import os
import unittest

from emostack.stimulus.outside import Arrival, Departure, FallingAsleep, Sight, Waking, Words
from tests.support.testEngine import testEngine

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class made:
    def __init__(self, reaction):
        self.reaction = reaction


class deciding:
    """The step of deciding for tests: it counts how many times it was asked and always lets the stimulus pass."""

    def __init__(self):
        self.asked = []

    def decide(self, being, context, stimuli, options, habituation=1.0, info=None, debias=True, damp=None):
        self.asked.append({"stimuli": list(stimuli), "options": list(options), "after": (info or {}).get("after")})
        return made("do_not_react")

    def small(self, context):
        return ""

    def _record(self, *call):
        pass


class testStream(unittest.TestCase):
    """The spirit of the stream (Eliza, 19.12.2026): nothing runs without a stimulus, and every stimulus goes the same way."""

    def setUp(self):
        self.test = testEngine()
        self.deciding = self.test.engine.deciding = deciding()
        self.stream = self.test.engine.stream("Tess")
        self.now = self.test.time.now

    def testNothingRunsWithoutAStimulus(self):
        for _ in range(5):
            self.assertFalse(self.stream.turn())
        self.assertEqual(self.test.processor.calls, [])
        self.assertEqual(self.deciding.asked, [])

    def testAStimulusStartsOneRunOfTheProcess(self):
        self.stream.sense(Words(self.now(), "Mia", "Hello there."))
        self.assertTrue(self.stream.turn())
        self.assertEqual(len(self.test.processor.callsFor("appraisal")), 1)      # it was felt
        self.assertEqual(len(self.deciding.asked), 1)                             # one decision
        self.assertEqual(len(self.stream.attention.focus.moments()), 1)           # it left a trace
        self.assertFalse(self.stream.turn())                                      # and then the process stops

    def testEveryKindOfStimulusGoesTheSameWay(self):
        kinds = [Waking(self.now(), 3600.0), Arrival(self.now(), "Mia"), Words(self.now(), "Mia", "Seven."),
                 Sight(self.now()), Departure(self.now(), "Mia"), FallingAsleep(self.now())]
        for n, stimulus in enumerate(kinds, 1):
            self.stream.sense(stimulus)
            self.assertTrue(self.stream.turn(), type(stimulus).__name__)
            self.assertEqual(len(self.deciding.asked), n, type(stimulus).__name__)                           # a decision after each
            self.assertEqual(len(self.test.processor.callsFor("appraisal")), n, type(stimulus).__name__)     # each was felt
            self.assertIsNotNone(stimulus.feeling, type(stimulus).__name__)
        self.assertEqual([asked["after"] for asked in self.deciding.asked],
                         ["waking", "arrival", "heard", "sight", "departure", "fallingAsleep"])
        self.assertTrue(self.stream.asleep)

    def testWhatCameFromOutsideIsNotLostWhenARunBreaks(self):
        calls = []

        def breaksOnce(*args, **more):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("the model did not answer")
            return made("do_not_react")
        self.deciding.decide = breaksOnce
        self.stream.sense(Words(self.now(), "Mia", "Are you there?"))
        with self.assertRaises(RuntimeError):
            self.stream.turn()
        self.assertTrue(self.stream.turn())                                       # the same words are taken again
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.stream.attention.focus.moments()), 1)
        self.assertFalse(self.stream.turn())

    def testAnsweringWearsAsSayingAloudDoes(self):
        seen = {}

        def keeps(being, context, stimuli, options, habituation=1.0, info=None, debias=True, damp=None):
            seen.update(damp or {})
            return made("do_not_react")
        self.deciding.decide = keeps
        self.test.engine._intentions().damp = lambda: {"say_aloud": 0.25}
        self.stream.sense(Words(self.now(), "Mia", "Seven."))
        self.stream.turn()
        self.assertEqual(seen.get("reply"), 0.25)

    def testWhoIsBesideFollowsWhatReachedTheBeing(self):
        self.stream.sense(Arrival(self.now(), "Mia"))
        self.stream.turn()
        self.assertEqual(list(self.stream.beside), ["Mia"])
        self.stream.sense(Departure(self.now(), "Mia"))
        self.stream.turn()
        self.assertEqual(list(self.stream.beside), [])

    def testTheProcessIsOneAndDoesNotAskWhatKindOfStimulusItHas(self):
        source = open(os.path.join(HERE, "emostack", "runtime", "stream.py"), encoding="utf-8").read()
        self.assertEqual(source.count(".decide("), 1, "the decision is made in one place")
        self.assertEqual(source.count(".arrived("), 1, "what arrived is set against the wants in one place")
        self.assertEqual(source.count("self.deciding.write(name, text, told"), 1, "the words said aloud are written in one place")
        self.assertEqual(source.count("isinstance("), 0, "the process does not ask which kind of stimulus it has")
        self.assertNotIn("emostack.stimulus.outside", source, "the process does not know the kinds of stimuli from outside")


if __name__ == "__main__":
    unittest.main()
