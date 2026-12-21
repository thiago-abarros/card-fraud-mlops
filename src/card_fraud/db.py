import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row, connect_timeout=5
    )


@contextmanager
def exclusive(key: str):
    """Serialize publishers across process workers. Session end releases the lock."""
    with connect() as db:
        db.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))", (key,))
        yield db


def audit(run_id, space, stage, status, **details):
    with connect() as db:
        db.execute(
            """INSERT INTO audit VALUES (%s,%s,%s,%s,%s,now())
            ON CONFLICT(flow_run_id) DO UPDATE SET status=excluded.status,
            details=excluded.details, recorded_at=now()""",
            (run_id, space, stage, status, Jsonb(details)),
        )
