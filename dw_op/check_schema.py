"""Compare the models with a database's schema, using Alembic. Only reads.

    python -m dw_op.check_schema [DATABASE_URL]

Without a URL it uses the app's config, as the app would. It lists every
difference in tables, columns, types, nullability, defaults, comments,
keys and indexes. Links the models declare but the database does not
enforce (it has no foreign key for them) are listed apart; they are
known, and not counted as differences.

The exit status is 1 when the models and the database differ, else 0.
Needs alembic (requirements-dev.txt).
"""

import sys

from dw_op.check_data import engine_from_config
from dw_op.models import Base

COMPARE = {'compare_type': True, 'compare_server_default': True}


def compare(engine, metadata=Base.metadata):
    """(differences, links not enforced by the database), each a list of lines."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with engine.connect() as conn:
        changes = compare_metadata(MigrationContext.configure(conn, opts=COMPARE), metadata)
    differences, unenforced = [], []
    for change in changes:
        for op in (change if isinstance(change, list) else [change]):
            if op[0] == 'add_fk':
                unenforced.append(_link(op[1]))
            else:
                differences.append(describe(op))
    return differences, unenforced


def _link(fk):
    return '%s.%s -> %s.%s' % (fk.table.name, ', '.join(fk.column_keys), fk.referred_table.name,
                               ', '.join(e.column.name for e in fk.elements))


def describe(op):
    """One line for one of Alembic's differences, 'database' being what the database has."""
    kind = op[0]
    if kind == 'add_table':
        return 'table %s: in the models, not in the database' % op[1].name
    if kind == 'remove_table':
        return 'table %s: in the database, not in the models' % op[1].name
    if kind == 'add_column':
        return 'column %s.%s: in the models, not in the database' % (op[2], op[3].name)
    if kind == 'remove_column':
        return 'column %s.%s: in the database, not in the models' % (op[2], op[3].name)
    if kind.startswith('modify_'):
        what = {'modify_type': 'type', 'modify_nullable': 'nullable', 'modify_default': 'default',
                'modify_comment': 'comment'}.get(kind, kind)
        return 'column %s.%s: %s is %s in the database, %s in the models' % (
            op[2], op[3], what, _value(op[5]), _value(op[6]))
    if kind == 'add_index':
        return 'index %s on %s: in the models, not in the database' % (op[1].name, op[1].table.name)
    if kind == 'remove_index':
        return 'index %s on %s: in the database, not in the models' % (op[1].name, op[1].table.name)
    if kind == 'remove_fk':
        return 'foreign key %s: in the database, not in the models' % _link(op[1])
    if kind in ('add_table_comment', 'remove_table_comment'):
        return 'table %s: comment differs' % op[1].name
    if kind in ('add_constraint', 'remove_constraint'):
        where = 'in the models, not in the database' if kind == 'add_constraint' else 'in the database, not in the models'
        return 'constraint %s on %s: %s' % (op[1].name, op[1].table.name, where)
    return repr(op)


def _value(value):
    arg = getattr(value, 'arg', value)  # a server default
    return repr(str(getattr(arg, 'text', arg))) if arg is not None else 'none'


def report(differences, unenforced, out=None):
    out = out or sys.stdout
    if differences:
        print('The models and the database differ in %d way(s):' % len(differences), file=out)
        for line in differences:
            print('  - ' + line, file=out)
    else:
        print('The models match the database.', file=out)
    if unenforced:
        print('Links the models declare that the database does not enforce (%d):' % len(unenforced), file=out)
        for line in unenforced:
            print('  - ' + line, file=out)
    return len(differences)


def main(argv):
    args = argv[1:]
    if len(args) > 1 or any(a.startswith('-') for a in args):
        sys.exit(__doc__)
    engine = engine_from_config(args[0] if args else None)
    return 1 if report(*compare(engine)) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
