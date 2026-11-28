"""Initial schema, indexes and FTS5 trigram triggers."""
from alembic import op
from backend.schema import SCHEMA
revision='0001_initial'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    op.get_bind().connection.driver_connection.executescript(SCHEMA)
def downgrade():
    raise RuntimeError('Destructive downgrade is deliberately disabled. Restore a verified backup.')
