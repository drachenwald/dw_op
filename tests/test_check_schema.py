"""python -m dw_op.check_schema, on SQLite."""

import io

import pytest
from sqlalchemy import create_engine, text

from dw_op import check_schema, collation
from dw_op.models import Base

pytest.importorskip('alembic')


@pytest.fixture
def engine(tmp_path):
    engine = collation.install(create_engine('sqlite:///%s' % (tmp_path / 'op.sqlite')))
    Base.metadata.create_all(engine)
    return engine


def test_a_schema_made_from_the_models_matches_them(engine):
    out = io.StringIO()

    assert check_schema.report(*check_schema.compare(engine), out=out) == 0
    assert out.getvalue() == 'The models match the database.\n'


def test_finds_what_has_drifted(engine):
    with engine.begin() as conn:
        conn.execute(text('ALTER TABLE personae ADD COLUMN nickname TEXT'))
        conn.execute(text('CREATE TABLE notes (id INTEGER PRIMARY KEY)'))
        conn.execute(text('DROP TABLE scroll_status'))
        conn.execute(text('CREATE INDEX crowns_by_name ON crowns (name)'))

    differences, unenforced = check_schema.compare(engine)

    assert sorted(differences) == [
        'column personae.nickname: in the database, not in the models',
        'index crowns_by_name on crowns: in the database, not in the models',
        'table notes: in the database, not in the models',
        'table scroll_status: in the models, not in the database',
    ]
    assert unenforced == []  # a link to the missing table is not reported apart


def test_main_exits_1_on_differences(engine, tmp_path, capsys):
    url = str(engine.url)
    assert check_schema.main(['check_schema', url]) == 0
    with engine.begin() as conn:
        conn.execute(text('ALTER TABLE personae ADD COLUMN nickname TEXT'))

    assert check_schema.main(['check_schema', url]) == 1
    assert 'column personae.nickname: in the database, not in the models' in capsys.readouterr().out
