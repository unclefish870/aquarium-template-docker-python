"""The Django app of the example module (DAT-03): its table lies in the program database.

The reference for a module with data of its own: the `AppConfig` derives from `ProgramApp`, so
that the router sends its tables to `/config/program.sqlite`.
"""

from app.platform.apps import ProgramApp


class ExampleConfig(ProgramApp):
    """The example module's table of exclusions."""

    name = "app.modules.example.adapters"
    label = "example"
