import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "skills" / "migrate"))
from convert_tasks import convert

OLD = """# Tasks: X

## Phase 1: Setup (Shared)

Jira: FT-2
Depends: none

- [X] T001 [P] Make a

## Phase 2: User Story 1 - Tap (P1)

### Tests

- [ ] T002 [P] [US1] Test it
- [ ] T003 [US1] Build it (depends on T001, T002)

## Dependencies

T001 before T003.
"""
NEW = """# Tasks: X

## 1. Setup (Shared)

Jira: FT-2
Depends: none

- [x] 1.1 Make a

## 2. User Story 1 - Tap (P1)

### Tests

- [ ] 2.1 Test it
- [ ] 2.2 Build it (depends on 1.1, 2.1)

## Dependencies

1.1 before 2.2.
"""


class Convert(unittest.TestCase):
    def test_phases_ids_and_references(self):
        self.assertEqual(convert(OLD), NEW)


unittest.main()
