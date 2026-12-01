"""Which door a token works at by its resource indicators (RFC 8707), also below a base path."""

from app.modules.accounts.accesses import Door
from app.modules.accounts.adapters.django_accesses import meant_for


def test_a_token_without_a_resource_works_at_both_doors() -> None:
    assert meant_for(None, Door.MCP)
    assert meant_for([], Door.API, "/aquarium")


def test_a_token_works_at_the_door_its_resource_names_with_or_without_the_base_path() -> None:
    """SEC-07: the program is the same through the reverse proxy and at the container."""
    there = ["https://nas.example.org/aquarium/mcp"]
    assert meant_for(there, Door.MCP, "/aquarium")
    assert meant_for(["http://nas:8080/mcp"], Door.MCP, "/aquarium")
    assert not meant_for(there, Door.MCP)  # without the base path it names another resource
    assert not meant_for(there, Door.API, "/aquarium")
    assert not meant_for(["https://nas.example.org/other/mcp"], Door.MCP, "/aquarium")
    assert meant_for(["https://nas.example.org/aquarium/api/v1"], Door.API, "/aquarium")
