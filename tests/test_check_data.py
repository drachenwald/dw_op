"""python -m dw_op.check_data, on the sample data with problems added."""

import datetime
import io

import pytest

from dw_op import check_data
from dw_op.models import Award, AwardType, Person, Persona, Reign, Title


def found(db, name):
    (c,) = [c for c in check_data.CHECKS if c.name == name]
    return check_data.run_checks(db.engine)[c]


def test_the_sample_data_is_clean(db):
    out = io.StringIO()

    assert check_data.report(check_data.run_checks(db.engine), out=out) == 0
    assert out.getvalue().endswith('0 problem(s) found by %d checks.\n' % len(check_data.CHECKS))


def test_person_without_official_persona(db):
    db.add(Person(id=12, region_id=1))
    db.add(Persona(id=120, name='James', person_id=12, official=0), Persona(id=121, name='Jim', person_id=12, official=0))

    assert found(db, 'people_without_official_persona') == ['person 12: James, Jim']


def test_person_with_several_official_personae(db):
    db.execute('UPDATE personae SET official = 1 WHERE id = 71')

    assert found(db, 'people_with_several_official_personae') == ['person 7: Aelfwynn, Old Name']


def test_listed_person_missing_a_name(db):
    db.add(Person(id=12, surname='Halfname', region_id=1, consent='same page'),
           Person(id=13, surname='Hidden', region_id=1, consent="don't show"))

    assert found(db, 'listed_people_missing_a_name') == ["person 12: surname 'Halfname', forename None"]


def test_broken_links_also_where_the_database_has_no_foreign_key(db):
    db.add(AwardType(id=99, name='Lost', precedence=1, group_id=77))
    db.add(Persona(id=130, name='Orphan', person_id=777, official=1))
    db.add(Award(id=9, type_id=99, persona_id=70, event_id=55, date='2020-01-01'))

    assert found(db, 'broken_links') == [
        'award_types 99: group_id 77 is not in groups',
        'personae 130: person_id 777 is not in people',
        'awards 9: event_id 55 is not in events',
    ]


@pytest.mark.parametrize('date', ['2022-01-32', '2022-02-30', '1/5/2020', '20200501', '', None])
def test_award_without_a_valid_date(db, date):
    db.add(Award(id=9, type_id=1, persona_id=80, event_id=1, date=date))

    assert found(db, 'awards_without_valid_date') == ['award 9 for Aelfric: %r' % date]


def test_award_in_the_future(db):
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    db.add(Award(id=9, type_id=1, persona_id=80, event_id=1, date=tomorrow))

    assert found(db, 'awards_in_the_future') == ['award 9 for Aelfric: %s' % tomorrow]


def test_award_year_differs_from_the_year_in_the_event_name(db):
    from dw_op.models import Event
    db.add(Event(id=3, name='Summer Coronation 2022'))
    db.add(Award(id=9, type_id=1, persona_id=80, event_id=3, date='2004-09-15'),
           Award(id=10, type_id=14, persona_id=80, event_id=3, date='2022-06-01'))

    assert found(db, 'award_year_differs_from_event') == ['award 9 for Aelfric: 2004-09-15, at Summer Coronation 2022']


def test_award_types_with_the_same_name_in_one_group(db):
    db.add(AwardType(id=15, name='Order of the Panache', precedence=300, group_id=2),
           AwardType(id=16, name='Order of the Panache', precedence=300, group_id=5))

    assert found(db, 'award_types_with_the_same_name') == ['group 2: Order of the Panache, 2 times (ids 14, 15)']


def test_reigns_with_bad_dates(db):
    db.add(Reign(id=3, sov1='A', sov2='B', begin='2001-13-01', end='2002-01-01'),
           Reign(id=4, sov1='C', sov2='D', begin='2003-05-01', end='2003-01-01'),
           Reign(id=5, sov1='E', sov2='F', begin='2004-01-01', end=''),
           Reign(id=6, sov1='G', sov2='H', begin='2005-01-01', end=None))

    assert found(db, 'reigns_with_bad_dates') == [
        "reign 3 (A and B): begins '2001-13-01'",
        'reign 4 (C and D): ends 2003-01-01, before it begins 2003-05-01',
        '2 reigns without an end: reign 5 (E and F); reign 6 (G and H)',
    ]


def test_one_ongoing_reign_is_fine(db):
    db.add(Reign(id=3, sov1='E', sov2='F', begin='2023-06-16', end=''))

    assert found(db, 'reigns_with_bad_dates') == []


def test_persona_with_several_main_titles(db):
    db.add(Title(id=3, persona_id=70, title='Mistress', main=True))

    assert found(db, 'personae_with_several_main_titles') == ['persona 70: Lady, Mistress']


def test_report_limits_examples_and_counts_problems(db):
    db.add(*[Award(id=100 + i, type_id=1, persona_id=80, event_id=1, date='bad') for i in range(5)])
    out = io.StringIO()

    problems = check_data.report(check_data.run_checks(db.engine), limit=2, out=out)

    assert problems == 5
    text = out.getvalue()
    assert '!! awards_without_valid_date: 5' in text
    assert text.count("   - award 10") == 2 and '... and 3 more' in text
    assert 'ok broken_links: 0' in text


def test_main_reads_read_only_and_exits_1_on_problems(tmp_path, capsys):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from dw_op import collation
    from dw_op.models import Base
    from tests import sample_data
    url = 'sqlite:///%s' % (tmp_path / 'op.sqlite')
    engine = collation.install(create_engine(url))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        sample_data.load(session)
        session.add(Award(id=9, type_id=1, persona_id=80, event_id=1, date='2022-01-32'))
        session.commit()

    assert check_data.main(['check_data', url, '--limit', '5']) == 1
    assert "award 9 for Aelfric: '2022-01-32'" in capsys.readouterr().out
    assert check_data.engine_from_config(url).connect().exec_driver_sql('PRAGMA query_only').scalar() == 1
