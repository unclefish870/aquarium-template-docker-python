"""Hypothesis strategies for the types of the program's own modules: a file of the project (QUA-14).

tests/conftest.py registers each for its type (`st.register_type_strategy`), so that every test
building the type takes it: `st.from_type`, `st.builds` of a type that holds it, and the contract
that the result of every command conforms to its JSON schema (tests/unit/catalog/test_schema.py,
CLI-06). A result that nests lists of records in lists can be too large for Hypothesis's general
form (its health check `data_too_large`); its strategy here keeps the lists short and still allows
an empty list, one entry and several. For example:

    PROJECT_STRATEGIES = {
        Line: st.builds(Line, taxes=st.lists(st.builds(Tax), max_size=2)),
        Report: st.builds(Report, lines=st.lists(st.from_type(Line), max_size=3)),
    }
"""

# Any (QUA-02): a strategy per type, of whatever type it builds.
from typing import Any

from hypothesis import strategies as st

# The type of the project -> the strategy that builds its examples.
PROJECT_STRATEGIES: dict[type[Any], st.SearchStrategy[Any]] = {}
