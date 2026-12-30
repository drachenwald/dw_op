"""Copy the database into another one, through the models.

    python -m dw_op.copy_db SOURCE_URL TARGET_URL

For example, MariaDB into a new SQLite file:

    python -m dw_op.copy_db mysql+mysqlconnector://op:op@127.0.0.1/drachdb sqlite:///op.sqlite

The target's tables are created from the models; it must not have them yet.
"""

import sys

from sqlalchemy import create_engine, insert, select

from dw_op import collation
from dw_op.models import Base


def copy(source, target):
    Base.metadata.create_all(target)
    counts = {}
    with source.connect() as src, target.begin() as dst:
        for table in Base.metadata.sorted_tables:  # parents before children
            rows = [row._asdict() for row in src.execute(select(table))]
            if rows:
                dst.execute(insert(table), rows)
            counts[table.name] = len(rows)
    return counts


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    counts = copy(create_engine(argv[1]), collation.install(create_engine(argv[2])))
    for name, n in counts.items():
        print('%-17s %d' % (name, n))


if __name__ == '__main__':
    main(sys.argv)
