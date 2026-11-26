"""Regression checks for scenario completion/failure parsing.
Run: python3 -m unittest discover -s tools -p 'test_scenario_report.py'
"""
from pathlib import Path
import tempfile
import unittest

from scenario_report import parse_logs


class ScenarioCompletionTests(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / 'raw'
            raw.mkdir()
            (raw / 'run.log').write_text(text)
            return parse_logs(directory)

    def test_timeout_is_not_a_new_scenario_or_a_pass(self):
        scenarios = self.parse(
            '[1] scenario: boss\n'
            '[2] scenario: failed boss: loop W0fa8,2 timed out at 0\n'
            '[3] scenario: aborted boss\n'
            '[4] scenario: next\n'
            '[5] scenario: end next\n'
            '[6] scenario: all done\n')
        self.assertEqual([s['name'] for s in scenarios], ['boss', 'next'])
        self.assertIn('timed out', scenarios[0]['failure'])
        self.assertEqual(scenarios[0]['end'], 3)
        self.assertNotIn('failure', scenarios[1])
        self.assertNotIn('truncated', scenarios[1])

    def test_frame_budget_exhaustion_is_not_completion(self):
        scenarios = self.parse('[1] scenario: boss\n[2] scenario-state: still fighting\n')
        self.assertEqual(len(scenarios), 1)
        self.assertTrue(scenarios[0]['truncated'])


if __name__ == '__main__':
    unittest.main()
