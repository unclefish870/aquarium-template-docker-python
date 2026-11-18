"""scripts/load_test.py: what it reads of `/metrics` (QUA-14)."""

import load_test

METRICS = """# TYPE aquarium_requests_total counter
aquarium_requests_total{route="api/v1/status",method="GET",status="200"} 40
aquarium_requests_total{route="api/v1/settings",method="POST",status="200"} 2
# TYPE aquarium_broker_requests_total counter
aquarium_broker_requests_total{door="web"} 42
aquarium_broker_requests_total{door="mcp"} 3
"""


def test_only_the_programs_answered_requests_count_not_what_the_brokers_took() -> None:
    assert load_test._counted_requests(METRICS) == 42
