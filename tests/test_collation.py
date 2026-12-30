"""Names compare without regard to case or accents, as on MariaDB."""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from dw_op import collation
from dw_op.models import Base, Crown


@pytest.mark.parametrize('pattern, value, matches', [
    ('%a%', 'Åström', True),
    ('%ione%', 'Íone', True),
    ('%AELF%', 'Ælfwynn', True),  # Æ is ae
    ('%oe%', 'Øernes', True),
    ('%oe%', 'Œrsted', True),
    ('a_e', 'Ane', True),
    ('a_e', 'Anne', False),
    ('50!%', '50%', True),
    ('50!%', '50x', False),
    ('%x%', None, None),
])
def test_like(pattern, value, matches):
    escape = '!' if '!' in pattern else None
    assert collation.like(pattern, value, escape) is matches


def test_names_sort_without_regard_to_case_or_accents():
    names = ['Styrbjörn', 'styråran', 'Ælfred', 'Adam', 'Zoe', 'Örn']

    assert sorted(names, key=collation.fold) == ['Adam', 'Ælfred', 'Örn', 'styråran', 'Styrbjörn', 'Zoe']


def test_sqlite_compares_like_mariadb():
    engine = collation.install(create_engine('sqlite://'))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Crown(id=i, name=n) for i, n in enumerate(['Zoe', 'ælfred', 'Adam', 'Örn'])])
        session.commit()

        assert session.scalars(select(Crown.name).order_by(Crown.name)).all() == ['Adam', 'ælfred', 'Örn', 'Zoe']
        assert session.scalars(select(Crown.name).where(Crown.name == 'ORN')).all() == ['Örn']
        assert session.scalars(select(Crown.name).where(Crown.name.ilike('%AE%'))).all() == ['ælfred']
