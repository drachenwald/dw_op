"""python -m dw_op.copy_db: a database copied through the models."""

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from dw_op import collation, copy_db
from dw_op.models import Award, Base, Persona
from tests import sample_data


def test_copies_every_table(tmp_path):
    source = collation.install(create_engine('sqlite://', poolclass=StaticPool))
    Base.metadata.create_all(source)
    with Session(source) as session:
        sample_data.load(session)
        session.commit()
    target = collation.install(create_engine('sqlite:///%s' % (tmp_path / 'copy.sqlite')))

    counts = copy_db.copy(source, target)

    assert counts['personae'] == 4 and counts['awards'] == 3 and len(counts) == len(Base.metadata.tables)
    with Session(target) as session:
        assert session.scalar(select(func.count()).select_from(Award)) == 3
        assert session.get(Persona, 70).name == 'Aelfwynn'
        assert session.get(Award, 1).last_updated.year == 2020
