import json
import unittest

from .practice import ask


class Backups(unittest.TestCase):
    """Backups (crypto layer 10)"""

    def test_fire_drill(self):
        """In the fire drill before these tests, the bank lost its ledger and got it back from a backup"""
        # tests/drill.sh compared the ledger itself. Without a good end, these tests wouldn't have started.
        log = [json.loads(row["entry"]) for row in ask("SELECT entry FROM audit.log ORDER BY number")]
        made, restored = ([e for e in log if e["event"] == event] for event in ("backup made", "backup restored"))
        self.assertTrue(made)
        self.assertEqual([entry["sha256"] for entry in made], [entry["sha256"] for entry in restored])
        self.assertEqual([entry["number"] - 1 for entry in made], [entry["back to entry"] for entry in restored])
