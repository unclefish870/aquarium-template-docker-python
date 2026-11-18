"""The Django app of the answers in the program database (DAT-11).

A request that changes the program's own data stores its answer there, in the transaction of the
change (platform/request_ids.py); the app derives from `ProgramApp`, so that the router sends its
table to `/config/program.sqlite`.
"""

from app.platform.apps import ProgramApp


class AnswersConfig(ProgramApp):
    """The table `program_answer` of the program database."""

    name = "app.platform.answers"
    label = "answers"
