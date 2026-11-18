"""The table of answers in the program database (DAT-11), as the core database has it."""

from app.platform.constraints import between
from app.platform.models import AnswerRow


class ProgramAnswer(AnswerRow):
    """The answers of requests whose change lies in the program database."""

    class Meta:
        """The table and its limits; Django wants names of their own in each database."""

        db_table = "program_answer"
        constraints = (
            between("program_answer", "key", 1, 2**63 - 1),
            between("program_answer", "status", 0, 999),
        )
