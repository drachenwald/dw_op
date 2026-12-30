"""Search helpers shared by the public search page and the recommend form."""

import itertools
import unicodedata

from flask import redirect, render_template, url_for
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased

from dw_op import db
from dw_op.models import LISTED, Person, Persona


class FormError(Exception):
  def __init__(self, message):
    super(FormError, self).__init__()
    self.message = message


def search_modern(surname, forename):
    query = (
        select(Person.id, Person.surname, Person.forename)
        .where(Person.consent.in_(LISTED))
        .order_by(Person.surname, Person.forename)
    )
    if surname:
        query = query.where(Person.surname.ilike('%{}%'.format(surname)))
    if forename or not surname:
        query = query.where(Person.forename.ilike('%{}%'.format(forename)))

    matches = db.query(query)

    if len(matches) == 1:
        return redirect(url_for(
            'public.person',
            surname=matches[0].surname,
            forename=matches[0].forename
        ))
    else:
        return render_template('choose_person.html', matches=matches)


SEARCH_TRANS = str.maketrans({
    'Æ': 'Ae',
    'æ': 'ae',
    'Œ': 'Oe',
    'œ': 'oe',
    'đ': 'd',
    'ø': 'o',
    'Ø': 'O',
    'þ': 'th',
    'Þ': 'Th',
    'ð': 'dh',
    'ß': 'ss'
})


def normalize(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).translate(SEARCH_TRANS)


def match_persona(name):
    sname = normalize(name)
    p1, p2 = aliased(Persona, name='p1'), aliased(Persona, name='p2')

    rows = db.query(
        select(p2.id, p2.name, p1.person_id, p2.official)
        .select_from(p1)
        .join(p2, p1.person_id == p2.person_id)
        .where(p1.search_name.ilike('%{}%'.format(sname)))
        .order_by(p1.person_id, p2.official.desc(), p2.name))

    results = [[i.name for i in gi] for _, gi in itertools.groupby(rows, lambda r: r.person_id)]
    # sort name groups by their header name
    results.sort(key=lambda x: (x[0].casefold(), x[0]))

    return results


def db_search_persona(name):
    """Official personae matching name (or with that persona id), with their other names."""
    p, p1, p2 = aliased(Persona, name='p'), aliased(Persona, name='p1'), aliased(Persona, name='p2')
    p_full = (
        select(p1.person_id, p1.id, func.aggregate_strings(p2.name, ', ').label('alt_names'), p1.name)
        .select_from(p1)
        .outerjoin(p2, and_(p1.person_id == p2.person_id, p2.official == 0))
        .where(p1.official == 1)
        .group_by(p1.id, p1.person_id, p1.name)
        .subquery('p_full')
    )
    query = (
        select(p_full.c.id, p_full.c.name, p_full.c.person_id, p_full.c.alt_names)
        .distinct()
        .select_from(p)
        .outerjoin(p_full, p.person_id == p_full.c.person_id)
        .order_by(p_full.c.name)
    )
    if name.isnumeric():
        query = query.where(p.id == name)
    else:
        pattern = '%{}%'.format(name)
        query = query.where(or_(p.name.ilike(pattern), p.search_name.ilike(pattern)))
    return db.query(query)


def search_persona(persona):
    #matches = match_persona(persona)
    matches = db_search_persona(persona)
    if len(matches) == 1:
        return redirect(url_for('public.persona', name=matches[0].name))
    else:
        return render_template('choose_persona.html', matches=matches)

def throw_if(*args):
    if any(args):
        raise FormError('Choose a single type of search.')


def stripped(d, k):
    return d.get(k, default='').strip() or None
