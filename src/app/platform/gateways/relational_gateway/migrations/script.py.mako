"""${message}

% if down_revision:
Revision ${up_revision}, after ${down_revision | comma,n}; made ${create_date.strftime("%Y-%m-%d")}.
% else:
Revision ${up_revision}, the first; made ${create_date.strftime("%Y-%m-%d")}.
% endif
Read and adapt it before it is committed: widen first, remove later (DAT-13). MariaDB and MySQL
keep each table at once: make only what is not there yet, so that a run after an interruption
passes.
"""

% if "sa." in (upgrades or ""):
import sqlalchemy as sa
% endif
from alembic import op
${imports if imports else ""}
% if "types." in (upgrades or ""):
from app.platform.gateways.relational_gateway import types
% endif
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    """Changes the tables to this revision; the program only migrates forward."""
    ${upgrades if upgrades else "pass"}
