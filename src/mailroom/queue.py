"""The Procrastinate app: the one object that knows how to put jobs into Postgres and how workers take them out.
Run a worker with:  procrastinate --app=mailroom.queue.app worker"""
import procrastinate

from mailroom.config import get_settings

app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(conninfo=get_settings().psycopg_dsn),
    import_paths=["mailroom.tasks"],   # modules the worker imports so that every @app.task is registered
)
