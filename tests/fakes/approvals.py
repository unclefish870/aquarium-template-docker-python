"""Requests that wait for a decision, in memory (QUA-09); the contract test keeps it honest."""

from datetime import datetime
from pathlib import Path

from app.modules.example import ApprovalMove, ApprovalState, PendingApproval
from app.modules.example.domain.pending_approval import ENDED
from app.platform.files import read_csv

# The moves as the reference database has them: its seed (DAT-09, DAT-15).
SEED = Path(__file__).resolve().parents[2] / "reference" / "seed" / "approval_move.csv"


def _moves(seed: Path) -> dict[tuple[str, str], str]:
    _header, *rows = read_csv(seed)
    return {(str(move), str(was)): str(to) for move, was, to in rows}


class InMemoryApprovalStore:
    """The requests by ID; the moves from the seed, or from another file in its form."""

    def __init__(self, seed: Path = SEED) -> None:
        self.rows: dict[str, PendingApproval] = {}
        self.moves = _moves(seed)

    def add(self, approval: PendingApproval) -> None:
        self.rows[approval.id] = approval

    def get(self, approval_id: str) -> PendingApproval | None:
        return self.rows.get(approval_id)

    def target(self, state: ApprovalState, move: ApprovalMove) -> ApprovalState | None:
        to = self.moves.get((move.value, state.value))
        return None if to is None else ApprovalState(to)

    def change(self, approval: PendingApproval, *, was: ApprovalState) -> bool:
        current = self.rows.get(approval.id)
        if current is None or current.state is not was:
            return False
        self.rows[approval.id] = approval
        return True

    def expire_waiting(self, now: datetime) -> int:
        lapsed = {
            key: approval.lapse(now, self.target(approval.state, ApprovalMove.LAPSE))
            for key, approval in self.rows.items()
        }
        expired = {key: a for key, a in lapsed.items() if a != self.rows[key]}
        self.rows.update(expired)
        return len(expired)

    def forget_ended(self, before: datetime) -> int:
        gone = [k for k, a in self.rows.items() if a.state in ENDED and a.expires < before]
        for key in gone:
            del self.rows[key]
        return len(gone)
