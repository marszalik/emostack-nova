from emostack.action.actionFactory import actionFactory
from emostack.containers.AccessibilitySlot import AccessibilitySlot
from emostack.emoThought.feelingWords import feelingWords
from emostack.hippocampus.Hippocampus import Hippocampus
from emostack.laws.fadingLaw import fadingLaw
from emostack.laws.forgettingThreshold import forgettingThreshold
from emostack.laws.reconsolidationLaw import reconsolidationLaw
from emostack.processes.fading.fading import fading
from emostack.processes.lastDays.lastDays import lastDays
from emostack.processes.recall.associationFilter import associationFilter
from emostack.processes.recall.recall import recall
from emostack.processes.recall.ruminationClusters import ruminationClusters
from emostack.processes.reconsolidation.reconsolidation import reconsolidation
from emostack.processes.sleep.sleep import sleep


class assembly:
    """Puts together the containers and processes of one being over the shared machinery."""

    def __init__(self, being, repositories, processor, embedder, time, parameters):
        self.being = being
        self.repositories = repositories
        self.processor = processor
        self.embedder = embedder
        self.time = time
        self.parameters = parameters
        self.words = feelingWords()
        self.actions = actionFactory()
        self.rumination = ruminationClusters()
        self.fadingLaw = fadingLaw(parameters["fadeFloor"], parameters["fadeTauDays"],
                                   parameters["fadeNegativeSlowdown"])
        self.hippocampus = Hippocampus(being.id, repositories["hippocampus"])
        self.slot = AccessibilitySlot(being.id, self.hippocampus, repositories["slot"], parameters["slotSize"],
                                      parameters["slotDays"])
        self.fading = fading(self.hippocampus, self.fadingLaw, time)
        self.reconsolidation = reconsolidation(self.hippocampus, self.fading,
                                               reconsolidationLaw(parameters["strengthClosing"]), time)

    def recall(self):
        return recall(self.hippocampus, self.embedder,
                      associationFilter(self.processor, self.words, self.parameters["filterKeep"]),
                      self.rumination, self.fadingLaw, self.time, self.parameters["recallCandidates"],
                      self.parameters["nameBonus"], self.parameters["strengthPassesFilter"],
                      self.parameters["recallByFeeling"])

    def sleep(self):
        return sleep(self.processor, self.hippocampus, self.time, self.words,
                     forgettingThreshold(self.parameters["forgettingCurve"]), self.parameters["anchorMinimum"])

    def lastDays(self):
        return lastDays(self.processor, self.repositories["lastDays"], self.being, self.parameters["lastDays"])
