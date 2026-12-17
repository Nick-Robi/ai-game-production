from __future__ import annotations

import unittest

from scripts import game_knowledge


class PlayerLanguageTests(unittest.TestCase):
    def test_player_symptoms(self):
        cases = {
            "When I tap jump a little early it ignores me": "Jump buffering",
            "My jumping feels unresponsive": "Jump buffering",
            "The camera makes me sick": "Accessibility",
            "The UI feels sluggish": "Perceived latency",
            "Other players teleport when the connection gets bad": "Entity interpolation",
            "My character gets stuck on the corners of platforms": "Corner correction",
            "Make a hero who can run, jump and climb": "Skinning",
            "The red panda needs to run, climb, and leap between rooftops": "Animation principles",
        }
        for prompt, topic in cases.items():
            with self.subTest(prompt=prompt):
                matches = game_knowledge.recommendations(prompt)
                self.assertTrue(any(item["term"].startswith(topic) for item in matches), matches)

    def test_distinct_contexts(self):
        cases = {
            "An early jump cut between two shots": "Jump buffering",
            "The player can teleport between shrines": "Entity interpolation",
            "A sick character in a camera shot": "Accessibility",
            "The menu lists slow enemies": "Perceived latency",
            "We climb the charts after our launch": "Skinning",
            "Paint the corners of the room": "Corner correction",
        }
        for prompt, topic in cases.items():
            with self.subTest(prompt=prompt):
                matches = game_knowledge.recommendations(prompt)
                self.assertFalse(any(item["term"].startswith(topic) for item in matches), matches)
