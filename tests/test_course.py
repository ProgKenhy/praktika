import unittest
from backend.course import COURSE, LESSONS, TASKS

PROFILES = [
    ("До года", [0, 0, 2], "product"),
    ("До года", [1, 2, 2], "process"),
]


class CourseTests(unittest.TestCase):
    def test_materials(self):
        self.assertEqual(len(LESSONS), 3)
        for unit in COURSE:
            self.assertTrue(
                unit.source.startswith("https://") and unit.scope and unit.version
            )
            self.assertEqual(len(set(unit.choices)), 3)
            self.assertIn(unit.correct, range(3))
        self.assertEqual([task[1] for task in TASKS], ["process", "product"])

    def test_profiles(self):
        for _, answers, target in PROFILES:
            self.assertEqual(
                [u.id for u, a in zip(COURSE, answers, strict=True) if a != u.correct],
                [target],
            )

    def test_workshops(self):
        from backend.course import WORKSHOP, reference

        self.assertEqual(WORKSHOP.keys(), LESSONS.keys())
        for topic, task in WORKSHOP.items():
            self.assertIn(task["correct"], range(len(task["choices"])))
            self.assertNotEqual(task["draft"], task["example"])
            self.assertEqual(reference(topic)["rule"], LESSONS[topic].rule)
