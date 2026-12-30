"""The rules on the models, as plain objects and, for hybrids, in SQL."""

import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from dw_op.models import Award, AwardType, Person, Persona, Reign, StoredDate, Title, parse_date, parse_typed_date


def person_with(*personae, **fields):
    person = Person(id=1, region_id=1, **fields)
    person.personae = list(personae)
    return person


def test_official_persona_and_other_names_newest_first():
    first, official, newest = (Persona(id=1, name='First', official=0), Persona(id=2, name='Official', official=1),
                               Persona(id=3, name='Newest', official=0))
    person_with(first, official, newest)

    for persona in (first, official, newest):
        assert persona.official_persona is official
        assert persona.other_names == ['Newest', 'First']


def test_without_an_official_persona_each_stands_for_itself():
    james, jim = Persona(id=1, name='James', official=0), Persona(id=2, name='Jim', official=0)
    person = person_with(james, jim)

    assert person.official_persona is None
    assert james.official_persona is james and james.other_names == ['Jim']
    assert jim.official_persona is jim and jim.other_names == ['James']


def test_titles():
    persona = Persona(id=1, name='Aelfwynn', official=1)
    persona.titles = [Title(id=1, title='Lady', main=True, display_title=True),
                      Title(id=2, title='Baroness', main=None, display_title=True),
                      Title(id=3, title='Hidden', main=False, display_title=False)]

    assert persona.shown_title == 'Lady'
    assert persona.alternative_titles == ['Baroness']
    persona.titles[0].display_title = False
    assert persona.shown_title == ''
    assert Persona(id=2, name='No titles', titles=[]).shown_title == ''


@pytest.mark.parametrize('pronouns, shown, expected', [('she/her', True, 'she/her'), ('she/her', False, ''),
                                                       (None, True, None)])
def test_shown_pronouns(pronouns, shown, expected):
    assert Persona(pronouns=pronouns, display_pronouns=shown).shown_pronouns == expected


@pytest.mark.parametrize('consent, listed, shown', [('same page', True, True), ('seperate pages', True, False),
                                                    ("don't show", False, False)])
def test_consent(consent, listed, shown):
    person = Person(consent=consent, surname='Smith', forename='Anna')

    assert person.listed is listed
    assert person.shows_modern_name is shown


def test_modern_name():
    assert Person(surname='Smith', forename='Anna').modern_name == 'Anna Smith'
    assert Person(surname='Smith').modern_name is None
    assert Person(surname='Smith').has_modern_name
    assert not Person().has_modern_name


@pytest.mark.parametrize('text, date', [('2020-05-01', datetime.date(2020, 5, 1)), ('2022-01-32', None),
                                        ('20200501', None), ('1/5/2020', None), ('', None), (None, None)])
def test_parse_date(text, date):
    assert parse_date(text) == date
    assert Award(date=text).given_on == date


def test_reign_dates():
    assert Reign(begin='2023-06-16', end='').ongoing
    assert Reign(begin='2023-06-16', end=None).ongoing
    assert not Reign(begin='2000-01-01', end='2000-06-01').ongoing
    assert Reign(begin='2000-01-01', end='2000-06-01').ends_on == datetime.date(2000, 6, 1)


@pytest.mark.parametrize('open_, recommendable, expected', [(1, True, True), (None, True, True), (0, True, False),
                                                            (1, False, False), (1, None, False)])
def test_can_be_recommended(open_, recommendable, expected):
    assert AwardType(open=open_, recommendable=recommendable).can_be_recommended is expected


def test_hybrids_in_sql(db):
    # The same rules as SQL, on the sample data.
    with Session(bind=db.connection) as session:
        assert session.scalars(select(Person.id).where(Person.listed).order_by(Person.id)).all() == [7, 8]
        assert session.scalars(select(Persona.id).where(Persona.is_official).order_by(Persona.id)).all() == [70, 80, 90]
        assert session.scalars(select(AwardType.id).where(AwardType.can_be_recommended).order_by(AwardType.id)).all() == [1, 14]


def test_stored_date_is_the_text_with_the_date_beside_it():
    good, bad = StoredDate('2020-05-01'), StoredDate('2022-01-32')

    assert good == '2020-05-01' and str(good) == '2020-05-01' and isinstance(good, str)
    assert good.date == datetime.date(2020, 5, 1)
    assert bad == '2022-01-32' and bad.date is None
    assert sorted([bad, good]) == ['2020-05-01', '2022-01-32']  # sorts as text, valid or not


def test_date_columns_read_as_stored_dates_and_take_dates(db):
    db.add(Award(id=9, type_id=1, persona_id=80, event_id=1, date=datetime.date(2021, 3, 4)),
           Award(id=10, type_id=1, persona_id=80, event_id=1, date='2022-01-32'))
    with Session(bind=db.connection) as session:
        stored = dict(session.execute(select(Award.id, Award.date).where(Award.id.in_([1, 9, 10]))).all())

    assert stored == {1: '2020-05-01', 9: '2021-03-04', 10: '2022-01-32'}
    assert all(isinstance(value, StoredDate) for value in stored.values())
    assert [stored[i].date for i in (1, 9, 10)] == [datetime.date(2020, 5, 1), datetime.date(2021, 3, 4), None]
    assert db.execute('SELECT date FROM awards WHERE id = 9').scalar() == '2021-03-04'  # kept as text


@pytest.mark.parametrize('typed, date', [
    ('2020-05-01', datetime.date(2020, 5, 1)), ('2020-5-1', datetime.date(2020, 5, 1)),
    ('2020/05/01', datetime.date(2020, 5, 1)), ('2020.5.1', datetime.date(2020, 5, 1)),
    ('20200501', datetime.date(2020, 5, 1)), (' 2020-05-01 ', datetime.date(2020, 5, 1)),
    ('2020-02-30', None), ('2020-13-01', None), ('1/5/2020', None), ('2020-05', None), ('', None), (None, None),
])
def test_parse_typed_date(typed, date):
    assert parse_typed_date(typed) == date
