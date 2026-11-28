from alembic import context
from sqlalchemy import engine_from_config, pool
config=context.config

def run():
    engine=engine_from_config(config.get_section(config.config_ini_section),prefix='sqlalchemy.',poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection,render_as_batch=True,transactional_ddl=False)
        with context.begin_transaction(): context.run_migrations()
if context.is_offline_mode(): raise RuntimeError('SQLite FTS migration requires an online database')
run()
