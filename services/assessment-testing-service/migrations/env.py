from alembic import context
from sqlalchemy import create_engine, pool

from assessment_testing_service.database import database_url
from assessment_testing_service.models import Base


def migrate(connection=None):
    if context.is_offline_mode():
        context.configure(url=database_url(), literal_binds=True, target_metadata=Base.metadata)
    else:
        context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if context.is_offline_mode() or connection is not None:
    migrate(connection)
else:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        migrate(connection)
