"""Runs all the tests, and says in plain words what each of them checked.

    docker compose --env-file tests/practice.env run --build --rm tests
"""

import sys
import unittest
from collections.abc import Iterator
from types import ModuleType

from . import test_backups, test_inspectors, test_lines, test_money, test_sign_in, test_statements
from .practice import give_out_passwords_and_phones

# The inspectors come last, so they also look at everything that the other tests did.
IN_THIS_ORDER = (test_sign_in, test_money, test_statements, test_lines, test_backups, test_inspectors)


def tests_in(module: ModuleType) -> Iterator[unittest.TestCase]:
    """The tests in the order in which they're written. Python itself would sort them by alphabet."""
    for group in vars(module).values():
        if isinstance(group, type) and issubclass(group, unittest.TestCase):
            yield from (group(name) for name in vars(group) if name.startswith("test_"))


def reason(details: str) -> str:
    """What went wrong, in one line. Python writes it below the last line of code that it shows."""
    last_place = details.split("\n  File ")[-1]
    return next(line for line in last_place.splitlines()[1:] if not line.startswith(" "))


class PlainWords(unittest.TestResult):
    """Shows the description of each test, with "ok" or "WRONG" in front of it."""

    group = None

    def startTest(self, test):
        super().startTest(test)
        if type(test) is not self.group:
            self.group = type(test)
            print(f"\n{self.group.__doc__}")
        self.so_far = len(self.failures), len(self.errors)

    def stopTest(self, test):
        super().stopTest(test)
        problems = self.failures[self.so_far[0] :] + self.errors[self.so_far[1] :]
        print(f"  {'WRONG' if problems else 'ok':6}{test.shortDescription()}")
        for part, details in problems:
            print("        ^", *getattr(part, "params", {}).values(), reason(details)[:150])


def main() -> None:
    give_out_passwords_and_phones()
    result = PlainWords()
    unittest.TestSuite(test for module in IN_THIS_ORDER for test in tests_in(module)).run(result)

    problems = result.failures + result.errors
    for test, details in problems:
        print(f"\n--- Details for programmers: {test}\n{details}")
    print(f"\nTests: {result.testsRun}. Problems found: {len(problems)}.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
