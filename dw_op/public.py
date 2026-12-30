"""Public pages: front page, search, persona pages, award lists, reigns, armorial."""

import itertools
from urllib.parse import unquote

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import and_, func, select
from sqlalchemy.orm import aliased

from dw_op import db
from dw_op.models import Award, AwardType, Crown, Event, Person, Persona, Region, Reign, Title
from dw_op.search import search_modern, search_persona, stripped, throw_if

bp = Blueprint('public', __name__)

# The persona whose name is shown for an award: the official one of the
# same person, whichever persona received it.
current = aliased(Persona, name='cur')
# Another persona of the same person, as in "all awards of this person".
same_person = aliased(Persona, name='p2')

MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December')


def award_rows(name_of=Persona, crown_required=False):
    """Award rows as the award tables show them: persona, award, date, crown, event.

    The persona column is name_of's name; joined to the award's persona
    when it is an alias. Without crown_required, awards without a crown
    are included, with no crown name.
    """
    query = (
        select(name_of.name.label('persona'), AwardType.name.label('award'), Award.date.label('date'),
               Crown.name.label('crown'), Event.name.label('event'))
        .select_from(Persona)
        .join(Award, Award.persona_id == Persona.id)
        .join(Award.type)
        .join(Award.event)
    )
    query = query.join(Award.crown) if crown_required else query.outerjoin(Award.crown)
    if name_of is current:
        query = query.join(current, current.person_id == Persona.person_id).where(current.official == 1)
    return query


@bp.route('/')
def front():
    return render_template(
        'front.html',
        last_updated=get_last_updated()
    )


@bp.route('/privacy')
def privacy():
    return render_template(
        'privacy.html'
    )

# FIXME: always display with most recent name

@bp.route('/persona/<name>', methods=['GET'])
def persona(name):
    uname = unquote(name)
    s = db.session()

    rows = s.execute(
        select(Persona, Person, Region.name, Title)
        .join(Persona.person)
        .join(Person.region)
        .outerjoin(Title, and_(Title.persona_id == Persona.id, Title.main == True))  # noqa: E712
        .where(Persona.name == uname)
    ).all()
    persona, person, region, main_title = rows[0]

    # The person's official persona; without one, the persona asked for.
    official = s.scalars(select(Persona).where(Persona.person_id == person.id, Persona.official == 1)).first() or persona
    other = [p.name for p in s.scalars(
        select(Persona).where(Persona.person_id == person.id, Persona.id != official.id).order_by(Persona.id.desc()))]
    alt_titles = [t.title for t in s.scalars(
        select(Title).where(Title.persona_id == official.id,
                            func.coalesce(Title.main, False) != True,  # noqa: E712
                            func.coalesce(Title.display_title, False) == True)  # noqa: E712
        .order_by(Title.id))]

    show_mod = person.consent == 'same page'
    mod_name = ''
    if show_mod:
        # As concat() did: no name when a part is missing.
        mod_name = None if None in (person.forename, person.surname) else '%s %s' % (person.forename, person.surname)

    emblazon = person.emblazon
    if emblazon:
        emblazon = url_for('static', filename='images/arms/' + emblazon)

    awards_of_person = (
        select(same_person.name.label('persona'), AwardType.name.label('award'), Award.date.label('date'),
               Crown.name.label('crown'), Event.name.label('event'), AwardType.precedence.label('precedence'))
        .distinct()
        .select_from(Persona)
        .join(same_person, same_person.person_id == Persona.person_id)
        .join(Award, Award.persona_id == same_person.id)
        .join(Award.type)
        .join(Award.event)
        .outerjoin(Award.crown)
        .where(Persona.name == uname)
    )
    awards = db.query(awards_of_person.order_by(Award.date, AwardType.name))
    highest = db.query(awards_of_person.order_by(AwardType.precedence.desc(), Award.date).limit(1))

    return render_template(
        'persona.html',
        name=official.name,
        other=other,
        region=region,
        has_modname=person.surname is not None or person.forename is not None,
        blazon=person.blazon,
        emblazon=emblazon,
        awards=awards,
        persona_id=official.id,
        arms_path=emblazon,
        highest=highest,
        pronouns=persona.pronouns if persona.display_pronouns else '',
        title=main_title.title if main_title and main_title.display_title else '',
        alt_titles=alt_titles,
        mod_name=mod_name,
        show_mod=show_mod
    )


# FIXME: fails with just one name component

@bp.route('/person/<surname>/<forename>', methods=['GET'])
def person(surname, forename):
    rows = (
        select(AwardType.name.label('award'), Award.date.label('date'), Crown.name.label('crown'),
               Event.name.label('event'))
        .select_from(Award)
        .join(Award.persona)
        .join(Persona.person)
        .join(Award.type)
        .join(Award.event)
        .outerjoin(Award.crown)
        .where(Person.surname == unquote(surname), Person.forename == unquote(forename))
    )
    awards = db.query(rows.order_by(Award.date, AwardType.name))
    highest = db.query(rows.order_by(AwardType.precedence.desc(), Award.date).limit(1))

    return render_template(
        'person.html',
        surname=unquote(surname),
        forename=unquote(forename),
        awards=awards,
        highest=highest
    )


# The award groups on the awards page, as the template names them.
AWARD_GROUPS = {
    'awards_sca': 1, 'awards_dw': 2, 'awards_id': 27, 'awards_nm': 3, 'awards_aa': 4,
    'awards_kc': 5, 'awards_st': 25, 'awards_gv': 30, 'awards_ep': 42,
}


# TODO: add checkbox for name when given vs name last used?

@bp.route('/awards', methods=['GET', 'POST'])
def awards():
    results = None

    award_types = db.query(
        select(AwardType.id, AwardType.name, AwardType.group_id)
        .where(AwardType.group_id.in_(AWARD_GROUPS.values()))
        .order_by(AwardType.name, AwardType.id))  # by id where names are the same
    lists = {key: [t for t in award_types if t.group_id == group] for key, group in AWARD_GROUPS.items()}

    if request.method == 'POST':
        a_ids = [int(v) for v in request.form if v.isdigit()]
        if len(a_ids) == 0:
            flash('Please choose at least one award type.', 'info')
            results = list()
        else:
            results = db.query(
                award_rows(current)
                .where(AwardType.id.in_(a_ids))
                .order_by(Award.date, Persona.name, AwardType.name))

    return render_template(
        'awards.html',
        **lists,
        results=results
    )


@bp.route('/date', methods=['GET'])
def date():
    begin = request.args['begin'].strip()
    end = request.args['end'].strip()

    results = db.query(
        award_rows()
        .where(func.date(begin) <= func.date(Award.date), func.date(Award.date) <= func.date(end))
        .order_by(Award.date, Persona.name, AwardType.name))

    return render_template(
        'date.html',
        begin=begin,
        end=end,
        results=results
    )


@bp.route('/award', methods=['GET'])
def award():
    award = request.args['award'].strip()

    results = db.query(
        award_rows(current)
        .where(AwardType.name.ilike('%{}%'.format(award)))
        .order_by(Award.date, Persona.name, AwardType.name))

    return render_template(
        'award.html',
        award=award,
        results=results
    )


@bp.route('/crown', methods=['GET'])
def crown():
    crown_id = request.args['crown_id']

    crown = db.query(select(Crown.name).where(Crown.id == crown_id))[0][0]
    results = db.query(
        award_rows(crown_required=True)
        .where(Crown.id == crown_id)
        .order_by(Award.date, Persona.name, AwardType.name))

    return render_template(
        'crown.html',
        crown=crown,
        results=results
    )


@bp.route('/op', methods=['GET', 'POST'])
def op():
    headers = None
    results = None

    if request.method == 'POST':
        min_precedence = int(request.form['precedence'].strip())
        results = db.query(order_of_precedence(min_precedence))

        headers = {
            1000: 'Duchy',
             900: 'County',
             800: 'Viscounty',
             700: 'Bestowed peerages',
             600: 'Court Barony',
             500: 'Grant of Arms awards',
             400: 'Grant of Arms',
             300: 'Award of Arms awards',
             200: 'Award of Arms',
             100: 'All awards'
        }

        results = itertools.groupby(results, key=lambda r: r.precedence)

    return render_template(
        'op.html',
        headers=headers,
        results=results
    )


def order_of_precedence(min_precedence):
    """Each person's highest award at or above min_precedence, earliest first.

    A person is listed once, under their highest award; among several
    awards of that precedence, the first one given counts.
    """
    def awards_by_person(*columns):
        return select(Persona.person_id, *columns).select_from(Award).join(Award.persona).join(Award.type)
    higher = awards_by_person(AwardType.precedence).subquery('pjoin')
    earlier = awards_by_person(Award.date, AwardType.precedence).subquery('djoin')

    return (
        select(current.name.label('persona'), Award.date.label('date'), AwardType.precedence.label('precedence'))
        .distinct()
        .select_from(Award)
        .join(Award.persona)
        .join(Award.type)
        .outerjoin(higher, and_(Persona.person_id == higher.c.person_id,
                                AwardType.precedence < higher.c.precedence))
        .outerjoin(earlier, and_(Persona.person_id == earlier.c.person_id,
                                 AwardType.precedence == earlier.c.precedence,
                                 Award.date > earlier.c.date))
        .join(current, current.person_id == Persona.person_id)
        .where(higher.c.precedence.is_(None), earlier.c.date.is_(None),
               AwardType.precedence >= min_precedence, current.official == 1)
        .order_by(AwardType.precedence.desc(), Award.date, current.name)
    )


# Drachenwald became a kingdom on this day; reigns before it were of the principality.
KINGDOM_SINCE = '1993-06-05'


@bp.route('/reigns', methods=['GET'])
def reigns():
    s = db.session()
    began = func.date(Reign.begin)
    principality = s.scalars(select(Reign).where(began < func.date(KINGDOM_SINCE)).order_by(Reign.begin)).all()
    kingdom = s.scalars(select(Reign).where(began >= func.date(KINGDOM_SINCE)).order_by(Reign.begin)).all()

    return render_template(
        'reigns.html',
        principality=principality,
        kingdom=kingdom
    )


# TODO: make an alphabetic index

@bp.route('/armorial', methods=['GET'])
def armorial():
    results = db.query(
        select(Persona.name, Person.emblazon)
        .select_from(Person)
        .join(Person.personae)
        .where(Person.emblazon.is_not(None), Person.emblazon != '', Persona.official == 1)
        .order_by(Persona.name))

    return render_template(
        'armorial.html',
        columns=6,
        results=results
    )


def get_crowns_list():
    return db.query(select(Crown.id, Crown.name).order_by(Crown.name))


def get_last_updated():
    last = db.query(select(func.max(Award.last_updated)))[0][0]
    if last is None:
        return "unknown date"
    # As MySQL's DATE_FORMAT(..., '%d %M %Y') wrote it, whatever the locale.
    return '%02d %s %d' % (last.day, MONTHS[last.month - 1], last.year)


@bp.route('/search', methods=['GET', 'POST'])
def search():
    if request.method == 'POST':
        persona = stripped(request.form, 'persona')
        forename = stripped(request.form, 'forename')
        surname = stripped(request.form, 'surname')
        begin = stripped(request.form, 'begin')
        end = stripped(request.form, 'end')
        crown = stripped(request.form, 'crown')
        award = stripped(request.form, 'award')

        try:
            if forename or surname:
                throw_if(persona, begin, end, crown, award)
                return search_modern(surname, forename)
            elif persona:
                throw_if(forename, surname, begin, end, crown, award)
                return search_persona(persona)
            elif begin or end:
                throw_if(forename, surname, persona, crown, award)
                return redirect(url_for('public.date', begin=begin, end=end))
            elif crown:
                throw_if(forename, surname, persona, begin, end, award)
                return redirect(url_for('public.crown', crown_id=crown))
            elif award:
                throw_if(forename, surname, persona, begin, end, crown)
                return redirect(url_for('public.award', award=award))
        except Exception as e:
            flash(e.message, 'error')

    crowns = get_crowns_list()
    return render_template(
        'search.html',
        crowns=crowns,
        last_updated=get_last_updated()
    )
