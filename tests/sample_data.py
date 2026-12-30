"""A small Order of Precedence for the unit tests.

Anna Smith is known as Aelfwynn (official) and Old Name. Aelfric
(Anne Smithson) and Duke Bjorn have one persona each. Bjorn's modern
name is not on file.
"""

import datetime

from dw_op.models import (
    Award, AwardCategory, AwardType, Crown, Event, Group, Person, Persona, Region, Reign, Scribe,
    ScrollStatus, Title,
)


def load(session):
    session.add_all([
        Region(id=1, name='Nordmark'),
        Region(id=2, name='Insulae Draconis'),
        Group(id=1, name='Society', accept_recommendations=False),
        Group(id=2, name='Drachenwald', accept_recommendations=True),
        Group(id=5, name='Nordmark', accept_recommendations=True),
        AwardCategory(id=1, category='Arts & Sciences'),
        AwardCategory(id=2, category='Service'),
        Crown(id=4, name='Erik & Ingrid'),
        Crown(id=5, name='Bjorn & Anna'),
        Event(id=1, name='Coronation'),
        Event(id=2, name='Crown Tournament'),
        Scribe(id=1, name='Anna Scribe'),
        ScrollStatus(id=1, name='Assigned'),
        ScrollStatus(id=4, name='Done'),
    ])
    session.flush()
    session.add_all([
        AwardType(id=1, name='Award of Arms', precedence=200, group_id=2, category_id=2, open=1,
                  recommendable=True, repeatable=False),
        AwardType(id=14, name='Order of the Panache', precedence=300, group_id=2, category_id=1,
                  recommendable=True, repeatable=False, tooltip='For arts'),
        AwardType(id=3, name='Duchy', precedence=1000, group_id=1, recommendable=False),
        Person(id=7, surname='Smith', forename='Anna', region_id=1, consent='same page',
               blazon='Azure, a bear Or', emblazon='bear.png'),
        Person(id=8, surname='Smithson', forename='Anne', region_id=2, consent='seperate pages'),
        Person(id=9, region_id=1, consent="don't show"),
    ])
    session.flush()
    session.add_all([
        Persona(id=70, name='Aelfwynn', person_id=7, official=1, search_name='Aelfwynn',
                pronouns='she/her', display_pronouns=True),
        Persona(id=71, name='Old Name', person_id=7, official=0, search_name='Old Name'),
        Persona(id=80, name='Aelfric', person_id=8, official=1, search_name='Aelfric',
                pronouns='they/them', display_pronouns=False),
        Persona(id=90, name='Duke Bjorn', person_id=9, official=1, search_name='Duke Bjorn'),
    ])
    session.flush()
    session.add_all([
        Title(id=1, persona_id=70, title='Lady', main=True, display_title=True),
        Title(id=2, persona_id=70, title='Baroness', main=False, display_title=True),
        Award(id=1, type_id=1, persona_id=70, crown_id=4, event_id=1, date='2020-05-01',
              scribe_id=1, scroll_status_id=1, last_updated=datetime.datetime(2020, 5, 1, 12, 0)),
        Award(id=2, type_id=3, persona_id=90, crown_id=5, event_id=2, date='1999-01-01',
              scribe_id=1, scroll_status_id=4, last_updated=datetime.datetime(2019, 3, 1)),
        Award(id=3, type_id=1, persona_id=80, crown_id=4, event_id=1, date='2001-01-01',
              last_updated=datetime.datetime(2018, 1, 1)),
        Reign(id=1, sov1='Erik', sov2='Ingrid', begin='1990-01-01', end='1990-06-01'),
        Reign(id=2, sov1='Bjorn', sov2='Anna', begin='2000-01-01', end='2000-06-01'),
    ])
