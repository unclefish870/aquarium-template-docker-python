"""Django tasks for the tests of the queue backend; imported once Django is set up."""

from django.tasks import TaskContext, task


@task(priority=5)
def add(first: int, second: int) -> int:
    """Adds two numbers."""
    return first + second


@task
def explode() -> None:
    """Fails, as a bug in a task would."""
    raise ValueError("boom")


@task(takes_context=True)
def which_attempt(context: TaskContext[[], int]) -> int:
    """Returns the attempt it runs in."""
    return context.attempt
