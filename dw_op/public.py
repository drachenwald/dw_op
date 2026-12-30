"""Public pages: front page, search, persona pages, award lists, reigns, armorial."""

import itertools
from urllib.parse import unquote

from flask import Blueprint, flash, redirect, render_template, request, url_for

from dw_op import db
from dw_op.search import search_modern, search_persona, stripped, throw_if

bp = Blueprint('public', __name__)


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
# FIXME: clean up queries

@bp.route('/persona/<name>', methods=['GET'])
def persona(name):
    import urllib.parse
    uname = urllib.parse.unquote(name)
    q = """SELECT people.id, 
		people.surname IS NOT NULL OR people.forename IS NOT NULL, 
		regions.name, 
		people.blazon, 
		people.emblazon,
		if(display_pronouns, pronouns, "") as pronouns,
		if(display_title, title, "") as title,
		if(consent = "Same page", concat(people.forename , " " , people.surname), "")  as mod_name,
		consent = "Same page" as show_mod
	FROM personae 
		JOIN people ON personae.person_id = people.id 
		JOIN regions ON people.region_id = regions.id 
		LEFT JOIN titles on personae.id = titles.persona_id
					and titles.main = True
	WHERE personae.name = :name"""
    person_id, has_modname, region, blazon, emblazon, pronouns, title, mod_name, show_mod = db.query(q, name=uname)[0]

    official_id, official_name = db.query('SELECT id, name FROM personae WHERE person_id = :person_id AND official = 1', person_id=person_id)[0];

    other = db.query('SELECT name FROM personae WHERE person_id = :person_id AND id != :official_id ORDER BY id desc', person_id=person_id, official_id=official_id);
    if other:
        other = [f.name for f in other]

    #alt_titles = db.query("select alt from alts where person_id = :person_id", person_id=person_id)
    #if alt_titles:
    #    alt_titles = [f[0] for f in alt_titles]	

    alt_titles = db.query("select title from titles where persona_id = :persona_id and COALESCE(main,0) !=1 and coalesce(display_title,0) order by id asc", persona_id=official_id)
    if alt_titles:
        alt_titles = [f.title for f in alt_titles]	
    
    #alt_titles = ["select title from titles where persona_id = :persona_id and COALESCE(main,0) !=1 and coalesce(display_title,0)", {"persona_id": official_id}]

    if emblazon:
        emblazon = url_for('static', filename='images/arms/' + emblazon)

    awards = db.query('SELECT DISTINCT p2.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event, award_types.precedence AS precedence FROM personae AS p1 JOIN personae AS p2 ON p1.person_id = p2.person_id JOIN awards ON p2.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id WHERE p1.name = :name ORDER BY awards.date, award_types.name', name=uname)
    highest= db.query('SELECT DISTINCT p2.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event, award_types.precedence AS precedence FROM personae AS p1 JOIN personae AS p2 ON p1.person_id = p2.person_id JOIN awards ON p2.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id WHERE p1.name = :name ORDER BY award_types.precedence desc, awards.date Limit 1', name=uname)

    return render_template(
        'persona.html',
        name=official_name,
        other=other,
        region=region,
        has_modname=has_modname,
        blazon=blazon,
        emblazon=emblazon,
        awards=awards,
        persona_id=official_id,
        arms_path=emblazon,
        highest=highest,
	pronouns=pronouns,
        title=title,
	alt_titles=alt_titles,
	mod_name=mod_name,
	show_mod=show_mod
    )


# FIXME: fails with just one name component

@bp.route('/person/<surname>/<forename>', methods=['GET'])
def person(surname, forename):

    awards = db.query('SELECT award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM awards JOIN personae ON awards.persona_id = personae.id JOIN people ON personae.person_id = people.id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id WHERE people.surname = :surname AND people.forename = :forename ORDER BY awards.date, award_types.name', surname=unquote(surname), forename=unquote(forename))
    highest = db.query('SELECT award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM awards JOIN personae ON awards.persona_id = personae.id JOIN people ON personae.person_id = people.id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id WHERE people.surname = :surname AND people.forename = :forename ORDER BY award_types.precedence desc, awards.date Limit 1', surname=unquote(surname), forename=unquote(forename))

    return render_template(
        'person.html',
        surname=unquote(surname),
        forename=unquote(forename),
        awards=awards,
        highest=highest
    )


# TODO: add checkbox for name when given vs name last used?

@bp.route('/awards', methods=['GET', 'POST'])
def awards():
    results = None

    awards_sca = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 1 ORDER BY award_types.name')
    awards_dw = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 2 ORDER BY award_types.name')
    awards_id = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 27 ORDER BY award_types.name')
    awards_nm = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 3 ORDER BY award_types.name')
    awards_aa = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 4 ORDER BY award_types.name')
    awards_kc = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 5 ORDER BY award_types.name')
    awards_st = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 25 ORDER BY award_types.name')
    awards_gv = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 30 ORDER BY award_types.name')
    awards_ep = db.query('SELECT award_types.id, award_types.name FROM award_types WHERE award_types.group_id = 42 ORDER BY award_types.name')

    if request.method == 'POST':
        a_ids = [int(v) for v in request.form if v.isdigit()]
        if len(a_ids) == 0:
            flash('Please choose at least one award type.', 'info')
            results = list()
        else:
            results = db.query('SELECT cur.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM awards JOIN personae ON awards.persona_id = personae.id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id JOIN personae AS cur ON personae.person_id = cur.person_id WHERE award_types.id IN :type_ids AND cur.official = 1 ORDER BY awards.date, personae.name, award_types.name', type_ids=a_ids)

    return render_template(
        'awards.html',
        awards_sca=awards_sca,
        awards_dw=awards_dw,
        awards_id=awards_id,
        awards_nm=awards_nm,
        awards_aa=awards_aa,
        awards_kc=awards_kc,
        awards_st=awards_st,
        awards_gv=awards_gv,
        awards_ep=awards_ep,
        results=results
    )


@bp.route('/date', methods=['GET'])
def date():
    begin = request.args['begin'].strip()
    end = request.args['end'].strip()
    results = None

    results = db.query('SELECT personae.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM personae JOIN awards ON personae.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id WHERE date(:begin) <= date(awards.date) AND date(awards.date) <= date(:end) ORDER BY awards.date, personae.name, award_types.name', begin=begin, end=end)

    return render_template(
        'date.html',
        begin=begin,
        end=end,
        results=results
    )


@bp.route('/award', methods=['GET'])
def award():
    award = request.args['award'].strip()
    results = None

    results = db.query('SELECT cur.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM personae JOIN awards ON personae.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id JOIN personae AS cur ON personae.person_id = cur.person_id WHERE award_types.name LIKE :award AND cur.official = 1 ORDER BY awards.date, personae.name, award_types.name', award='%{}%'.format(award))

    return render_template(
        'award.html',
        award=award,
        results=results
    )


@bp.route('/crown', methods=['GET'])
def crown():
    crown_id = request.args['crown_id']
    results = None


    crown = db.query_value('SELECT name FROM crowns WHERE id = :crown_id', crown_id=crown_id)

    results = db.query('SELECT personae.name AS persona, award_types.name AS award, awards.date AS date, crowns.name AS crown, events.name AS event FROM personae JOIN awards ON personae.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id JOIN crowns ON awards.crown_id = crowns.id WHERE crowns.id = :crown_id ORDER BY awards.date, personae.name, award_types.name', crown_id=crown_id)

    return render_template(
        'crown.html',
        crown=crown,
        results=results
    )


# FIXME: simplify query?

@bp.route('/op', methods=['GET', 'POST'])
def op():
    headers = None
    results = None

    if request.method == 'POST':
        min_precedence = int(request.form['precedence'].strip())
        results = db.query('SELECT DISTINCT cur.name AS persona, awards.date AS date, award_types.precedence AS precedence FROM awards JOIN personae ON awards.persona_id = personae.id JOIN award_types ON awards.type_id = award_types.id LEFT JOIN (SELECT personae.person_id, award_types.precedence FROM awards JOIN personae ON awards.persona_id = personae.id JOIN award_types ON awards.type_id = award_types.id) AS pjoin ON personae.person_id = pjoin.person_id AND award_types.precedence < pjoin.precedence LEFT JOIN (SELECT personae.person_id, awards.date, award_types.precedence FROM awards JOIN personae ON awards.persona_id = personae.id JOIN award_types ON awards.type_id = award_types.id) AS djoin ON personae.person_id = djoin.person_id AND award_types.precedence = djoin.precedence AND awards.date > djoin.date JOIN personae AS cur ON personae.person_id = cur.person_id WHERE pjoin.precedence IS NULL AND djoin.date IS NULL AND award_types.precedence >= :min_precedence AND cur.official = 1 ORDER BY award_types.precedence DESC, awards.date, cur.name', min_precedence=min_precedence)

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


@bp.route('/reigns', methods=['GET'])
def reigns():
    principality = db.query("SELECT CONCAT(sov1, ' and ', sov2) AS sovereigns, begin, end FROM reigns WHERE date(begin) < date('1993-06-05') ORDER BY begin")
    kingdom = db.query("SELECT CONCAT(sov1, ' and ', sov2) AS sovereigns, begin, end FROM reigns WHERE date(begin) >= date('1993-06-05') ORDER BY begin")

    return render_template(
        'reigns.html',
        principality=principality,
        kingdom=kingdom
    )


# TODO: make an alphabetic index

@bp.route('/armorial', methods=['GET'])
def armorial():
    results = db.query('SELECT personae.name, people.emblazon FROM people JOIN personae ON personae.person_id = people.id WHERE people.emblazon IS NOT NULL AND people.emblazon != \'\' AND personae.official = 1 ORDER BY personae.name')

    return render_template(
        'armorial.html',
        columns=6,
        results=results
    )


def get_crowns_list():
    return db.query('SELECT id, name FROM crowns ORDER BY name')

def get_last_updated():
    # https://dev.mysql.com/doc/refman/8.0/en/date-and-time-functions.html#function_date-format
    date_format = '%d %M %Y' # https://dev.mysql.com/doc/refman/8.0/en/date-and-time-functions.html#function_date-format
    other = db.query_value('SELECT DATE_FORMAT(max(last_updated), \'%s\') FROM awards WHERE last_updated IS NOT NULL' % date_format)

    if other:
       return other
    else:
        return "unknown date"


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
