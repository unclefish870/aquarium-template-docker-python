"""scripts/load_test.py: what it reads of `/metrics` and which times it checks (QUA-14)."""

import load_test

METRICS = """# TYPE aquarium_requests_total counter
aquarium_requests_total{route="api/v1/status",method="GET",status="200"} 40
aquarium_requests_total{route="api/v1/settings",method="POST",status="200"} 2
# TYPE aquarium_steward_requests_total counter
aquarium_steward_requests_total{door="web"} 42
aquarium_steward_requests_total{door="mcp"} 3
"""


def test_only_the_programs_answered_requests_count_not_what_the_stewards_took() -> None:
    assert load_test._counted_requests(METRICS) == 42


def test_a_rare_changing_kind_counts_only_with_all_changes() -> None:
    times = {"status": [0.1] * 3, "change setting": [1.0] * 60, "backup": [2.5] * 3}
    groups = load_test.checked(times)
    assert set(groups) == {"status", "change setting", "changes"}
    assert sorted(groups["changes"]) == [1.0] * 60 + [2.5] * 3
    assert load_test._limit_of("changes", 1.0) == 3.0


def test_a_frequent_changing_kind_is_checked_alone_as_well() -> None:
    times = {"change setting": [1.0] * 50, "backup": [1.5] * 50}
    assert set(load_test.checked(times)) == {"change setting", "backup", "changes"}
