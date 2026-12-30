"""Look for records the app does not expect. Only reads.

    python -m dw_op.check_data [DATABASE_URL] [--limit N]

Without a URL it uses the app's config (config.py, or DW_OP_CONFIG), as
the app would. Each check prints what it found, at most N examples
(default 20). The exit status is 1 when anything was found, else 0.
"""

import datetime
import re
import sys
from collections import namedtuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from dw_op.models import Award, AwardType, Base, Event, Person, Persona, Reign, Title, parse_date

Check = namedtuple('Check', 'name description run')
CHECKS = []

YEAR_IN_NAME = re.compile(r'\b(1[89]\d\d|20\d\d)\b')


def check(description):
    def register(run):
        CHECKS.append(Check(run.__name__, description, run))
        return run
    return register


@check('People with no official persona: pages and searches fall back to the persona asked for.')
def people_without_official_persona(session):
    rows = session.execute(
        select(Persona.person_id, func.aggregate_strings(Persona.name, ', '))
        .group_by(Persona.person_id)
        .having(func.sum(Persona.official) == 0)
        .order_by(Persona.person_id))
    return ['person %s: %s' % (person_id, names) for person_id, names in rows]


@check('People with more than one official persona: the app shows one of them.')
def people_with_several_official_personae(session):
    rows = session.execute(
        select(Persona.person_id, func.aggregate_strings(Persona.name, ', '))
        .where(Persona.is_official)
        .group_by(Persona.person_id)
        .having(func.count() > 1)
        .order_by(Persona.person_id))
    return ['person %s: %s' % (person_id, names) for person_id, names in rows]


@check('People listed by modern name without both a surname and a forename: their search result cannot link to them.')
def listed_people_missing_a_name(session):
    rows = session.execute(
        select(Person.id, Person.surname, Person.forename)
        .where(Person.listed, or_(Person.surname.is_(None), Person.surname == '',
                                  Person.forename.is_(None), Person.forename == ''))
        .order_by(Person.id))
    return ['person %s: surname %r, forename %r' % tuple(row) for row in rows]


@check('Links to records that do not exist. The database enforces only some of these links.')
def broken_links(session):
    found = []
    for table in Base.metadata.sorted_tables:
        (key,) = table.primary_key.columns
        for fk in sorted(table.foreign_keys, key=lambda fk: fk.parent.name):
            parent = fk.column.table.alias('parent')
            rows = session.execute(
                select(key, fk.parent)
                .outerjoin(parent, fk.parent == parent.c[fk.column.name])
                .where(fk.parent.is_not(None), parent.c[fk.column.name].is_(None))
                .order_by(key))
            found += ['%s %s: %s %s is not in %s' % (table.name, row_id, fk.parent.name, value, fk.column.table.name)
                      for row_id, value in rows]
    return found


@check('Awards without a valid date (YYYY-MM-DD): they sort oddly and drop out of date searches.')
def awards_without_valid_date(session):
    rows = session.execute(select(Award.id, Award.date, Persona.name).join(Award.persona).order_by(Award.id))
    return ['award %s for %s: %r' % (award_id, name, date) for award_id, date, name in rows if parse_date(date) is None]


@check('Awards dated in the future.')
def awards_in_the_future(session):
    today = datetime.date.today()
    rows = session.execute(select(Award.id, Award.date, Persona.name).join(Award.persona).order_by(Award.id))
    return ['award %s for %s: %s' % (award_id, name, date) for award_id, date, name in rows
            if (parse_date(date) or datetime.date.min) > today]


@check("Awards whose year is not the year in their event's name: maybe the wrong event or date.")
def award_year_differs_from_event(session):
    rows = session.execute(
        select(Award.id, Award.date, Event.name, Persona.name).join(Award.event).join(Award.persona).order_by(Award.id))
    found = []
    for award_id, date, event, persona in rows:
        given, years = parse_date(date), set(YEAR_IN_NAME.findall(event))
        if given and years and str(given.year) not in years:
            found.append('award %s for %s: %s, at %s' % (award_id, persona, date, event))
    return found


@check('Award types with the same name in the same group: they look alike on the awards page.')
def award_types_with_the_same_name(session):
    rows = session.execute(
        select(AwardType.group_id, AwardType.name, func.count())
        .group_by(AwardType.group_id, AwardType.name)
        .having(func.count() > 1)
        .order_by(AwardType.group_id, AwardType.name))
    found = []
    for group_id, name, n in rows:
        ids = session.scalars(select(AwardType.id).where(AwardType.group_id == group_id, AwardType.name == name)
                              .order_by(AwardType.id)).all()
        found.append('group %s: %s, %d times (ids %s)' % (group_id, name, n, ', '.join(map(str, ids))))
    return found


@check('Reigns with an invalid date, ending before they begin, or more than one without an end.')
def reigns_with_bad_dates(session):
    found, ongoing = [], []
    for reign in session.scalars(select(Reign).order_by(Reign.id)):
        begin, end = reign.begins_on, reign.ends_on
        label = 'reign %s (%s and %s)' % (reign.id, reign.sov1, reign.sov2)
        if begin is None:
            found.append('%s: begins %r' % (label, reign.begin))
        if reign.ongoing:
            ongoing.append(label)
        elif end is None:
            found.append('%s: ends %r' % (label, reign.end))
        elif begin and end < begin:
            found.append('%s: ends %s, before it begins %s' % (label, reign.end, reign.begin))
    if len(ongoing) > 1:
        found.append('%d reigns without an end: %s' % (len(ongoing), '; '.join(ongoing)))
    return found


@check('Personae with more than one main title: the persona page shows one of them.')
def personae_with_several_main_titles(session):
    rows = session.execute(
        select(Title.persona_id, func.aggregate_strings(Title.title, ', '))
        .where(Title.main == True)  # noqa: E712
        .group_by(Title.persona_id)
        .having(func.count() > 1)
        .order_by(Title.persona_id))
    return ['persona %s: %s' % (persona_id, titles) for persona_id, titles in rows]


def run_checks(engine):
    """{check: [problems]} for every check, in order."""
    with Session(engine) as session:
        return {c: c.run(session) for c in CHECKS}


def report(results, limit=20, out=None):
    out = out or sys.stdout
    problems = 0
    for c, found in results.items():
        problems += len(found)
        print('%s %s: %d' % ('!!' if found else 'ok', c.name, len(found)), file=out)
        if found:
            print('   ' + c.description, file=out)
            for line in found[:limit]:
                print('   - ' + line, file=out)
            if len(found) > limit:
                print('   ... and %d more' % (len(found) - limit), file=out)
    print('%d problem(s) found by %d checks.' % (problems, len(results)), file=out)
    return problems


def engine_from_config(url=None):
    """A read-only engine, as the app's own: for url, or from the app's config."""
    from dw_op import create_app
    from dw_op.db import create_db_engine
    return create_db_engine({'DB_URL': url} if url else create_app().config)


def main(argv):
    args, limit = list(argv[1:]), 20
    if '--limit' in args:
        i = args.index('--limit')
        limit = int(args[i + 1])
        del args[i:i + 2]
    if len(args) > 1 or any(a.startswith('-') for a in args):
        sys.exit(__doc__)
    engine = engine_from_config(args[0] if args else None)
    return 1 if report(run_checks(engine), limit) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
