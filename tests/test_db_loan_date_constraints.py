import unittest

from db.db import LOAN_DATE_CONSTRAINTS, _ensure_loan_date_constraints


class FakeDB:
    def __init__(self, existing):
        self.existing = existing
        self.statements = []

    def _query(self, sql, params=()):
        self.query = (sql, params)
        return [{"CONSTRAINT_NAME": name} for name in self.existing]

    def _execute(self, sql, params=()):
        self.statements.append(sql)


class LoanDateConstraintTests(unittest.TestCase):
    def test_adds_both_constraints_when_missing(self):
        db = FakeDB(set())

        _ensure_loan_date_constraints(db)

        self.assertEqual(db.statements, list(LOAN_DATE_CONSTRAINTS.values()))

    def test_skips_constraints_that_already_exist(self):
        db = FakeDB(set(LOAN_DATE_CONSTRAINTS))

        _ensure_loan_date_constraints(db)

        self.assertEqual(db.statements, [])

    def test_adds_only_the_missing_constraint(self):
        existing = {"chk_loan_period_dates"}
        db = FakeDB(existing)

        _ensure_loan_date_constraints(db)

        self.assertEqual(
            db.statements,
            [LOAN_DATE_CONSTRAINTS["chk_loan_return_dates"]],
        )


if __name__ == "__main__":
    unittest.main()
