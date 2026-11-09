"""A program app of the next version, for the tests of the two databases (DAT-03)."""

from app.platform.apps import ProgramApp


class LaterProgramConfig(ProgramApp):
    """One migration that adds a table, in the program database."""

    name = "fakes.later_program"
    label = "later_program"
