"""Search helpers shared by the public search page and the recommend form."""

import itertools
import unicodedata

from flask import redirect, render_template, url_for
from sqlalchemy import column, select, table

from dw_op import db


class FormError(Exception):
  def __init__(self, message):
    super(FormError, self).__init__()
    self.message = message


people = table('people', column('id'), column('surname'), column('forename'), column('consent'))

# People who agreed to be listed by their modern name.
LISTED = ('seperate pages', 'same page')


def search_modern(surname, forename):
    query = (
        select(people.c.id, people.c.surname, people.c.forename)
        .where(people.c.consent.in_(LISTED))
        .order_by(people.c.surname, people.c.forename)
    )
    if surname:
        query = query.where(people.c.surname.like('%{}%'.format(surname)))
    if forename or not surname:
        query = query.where(people.c.forename.like('%{}%'.format(forename)))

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

    rows = db.query('SELECT p2.id, p2.name, p1.person_id, p2.official FROM personae AS p1 JOIN personae AS p2 ON p1.person_id = p2.person_id WHERE p1.search_name LIKE :name ORDER BY p1.person_id, p2.official DESC, p2.name', name='%{}%'.format(sname))

    results = [[i.name for i in gi] for _, gi in itertools.groupby(rows, lambda r: r.person_id)]
    # sort name groups by their header name
    results.sort(key=lambda x: (x[0].casefold(), x[0]))

    return results

def db_search_persona(name):
    if(name.isnumeric()):
        return db.query("""SELECT DISTINCT p_full.id, p_full.name, p_full.person_id, alt_names
FROM personae p
	LEFT JOIN (SELECT p1.person_id, p1.id, group_concat(p2.name SEPARATOR ', ') AS alt_names, p1.name
			FROM personae AS p1
					LEFT JOIN personae AS p2 ON p1.person_id = p2.person_id AND p2.official = 0
			WHERE p1.official = 1
			GROUP BY p1.id) AS p_full
			ON p.person_id = p_full.person_id
WHERE p.id =:id ORDER BY p_full.name""", id=name)
    else:
        return db.query("""SELECT DISTINCT p_full.id, p_full.name, p_full.person_id, alt_names
FROM personae p
	LEFT JOIN (SELECT p1.person_id, p1.id, group_concat(p2.name SEPARATOR ', ') AS alt_names, p1.name
			FROM personae AS p1
					LEFT JOIN personae AS p2 ON p1.person_id = p2.person_id AND p2.official = 0
			WHERE p1.official = 1
			GROUP BY p1.id) AS p_full
			ON p.person_id = p_full.person_id
WHERE p.name LIKE :name OR p.search_name LIKE :name ORDER BY p_full.name""", name='%{}%'.format(name))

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
