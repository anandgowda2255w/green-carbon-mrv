"""Import a legacy SQLite file into PostgreSQL; source is opened read-only."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from . import store as s
from .db import save
from .models import Field, ROOT


def migrate(source, target=None):
    uri = Path(source).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as old, s.transaction(target) as new:
        rows = old.execute("SELECT payload FROM fields ORDER BY year,field_id")
        return sum(
            save(new, Field.model_validate_json(row[0]), actor="migration")
            for row in rows
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?", default=ROOT / "data/fields.db")
    print("Migrated", migrate(parser.parse_args().source), "records")
