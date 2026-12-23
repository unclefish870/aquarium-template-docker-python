"""A person's approval of a command's work: how a use case asks, and what it gets (DAT-10).

A command marked `approval` in the catalog runs as a job. Its use case gets the approval as the
argument `approval`: `None` the first time. It then prepares and checks what it can, changes
nothing, and raises `ApprovalNeededError` with the question for the person. The job waits without
a process until somebody approves or rejects it, or its time is over (module `jobs`); approved, the
command runs again from its start, with the approval.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from app.kernel.errors import BlockedError

# How long a question waits for an answer when the use case names no time of its own.
APPROVAL_VALID = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class Approval:
    """What a person approved; it counts for one run of the command.

    Attributes:
        by: The account that approved; `None` in the terminal.
        input: What the person entered, such as the code of a confirmation; `None` without one. It
            is never shown, logged or kept.
    """

    by: str | None
    input: str | None = field(default=None, repr=False)


class ApprovalNeededError(BlockedError):
    """The command goes on only once a person approved it; its job waits for that (DAT-10).

    Args:
        question: Key of the question below `approval.` in the i18n files.
        needs_input: The person has to enter something, which the question names.
        valid_for: How long the question waits; afterward the job is stopped.
        **values: Values for the placeholders of the question.

    Raises:
        ValueError: `valid_for` is not positive.
    """

    def __init__(
        self,
        question: str,
        /,
        *,
        needs_input: bool = False,
        valid_for: timedelta = APPROVAL_VALID,
        **values: str | int | bool | None,
    ) -> None:
        if valid_for <= timedelta(0):
            raise ValueError(f"valid_for must be positive: {valid_for!r}")
        super().__init__("approval_needed", question=question)
        self.question = question
        self.needs_input = needs_input
        self.valid_for = valid_for
        self.values = values
