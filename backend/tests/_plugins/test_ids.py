"""
The `test_id` marker: ties a test to the test case(s) it proves, by the IDs in
its story (the workspace's `docs/WORKFLOW.md`).

    @pytest.mark.test_id("APT-001")
    async def test_a_client_books_an_open_slot(...): ...

    pytestmark = pytest.mark.test_id("APT-002")   # every test in the module

- The marker itself is registered in pytest.ini, with the others.
- IDs are checked at collection: anything that isn't `XXX-NNN` stops the run.
- `pytest --test-id APT-001` (repeatable; `make test ID=APT-001`) runs only the tests with that ID,
  and stops the run if no collected test carries it, so it can't pass by
  deselecting everything.
- `pytest --collect-only -q --list-test-ids` prints `test-id: XXX-NNN` for each
  ID the collected tests carry: how verify.sh tells which suite has an ID, since
  a grep also finds comments, strings and bytecode.
- Each ID is added to the test's `user_properties`, so it shows up in JUnit
  reports (`--junitxml`).

Marking is optional: an unmarked test runs as usual.
"""

import re

import pytest

MARKER = "test_id"
TEST_ID_PATTERN = re.compile(r"^[A-Z]{3}-\d{3}$")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--test-id",
        action="append",
        default=[],
        metavar="XXX-NNN",
        help="Only run tests marked with this test ID (repeatable).",
    )
    parser.addoption(
        "--list-test-ids",
        action="store_true",
        help="Print every test ID the collected tests carry, as `test-id: XXX-NNN` lines.",
    )


def _test_ids(item: pytest.Item) -> set[str]:
    ids: set[str] = set()
    for marker in item.iter_markers(name=MARKER):
        if not marker.args:
            raise pytest.UsageError(f"{item.nodeid}: @pytest.mark.{MARKER}() needs at least one ID")
        for test_id in marker.args:
            if not isinstance(test_id, str) or not TEST_ID_PATTERN.match(test_id):
                raise pytest.UsageError(
                    f"{item.nodeid}: {test_id!r} isn't a test ID (expected XXX-NNN, e.g. PLT-001)"
                )
            ids.add(test_id)
    return ids


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    wanted = set(config.getoption("test_id") or [])
    selected: list[pytest.Item] = []
    deselected: list[pytest.Item] = []

    carried: set[str] = set()

    for item in items:
        ids = _test_ids(item)
        carried |= ids
        for test_id in sorted(ids):
            item.user_properties.append((MARKER, test_id))
        (selected if not wanted or ids & wanted else deselected).append(item)

    if missing := wanted - carried:
        raise pytest.UsageError(f"no test carries {', '.join(sorted(missing))}")
    if config.getoption("list_test_ids"):
        reporter = config.pluginmanager.get_plugin("terminalreporter")
        for test_id in sorted(carried):
            reporter.write_line(f"test-id: {test_id}")

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected
