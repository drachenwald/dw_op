"""The public award recommendation form, and sending it on to the Crowns."""

import datetime
import itertools
import textwrap

import sqlalchemy.exc
from flask import Blueprint, current_app, flash, render_template, request
from sqlalchemy import and_, case, or_, select
from sqlalchemy.orm import aliased

from dw_op import google_services
from dw_op import db
from dw_op.search import db_search_persona, normalize, stripped
from dw_op.models import Award, AwardCategory, AwardType, Group, Person, Persona, Region

bp = Blueprint('recommend', __name__)

# Another persona of the same person.
same_person = aliased(Persona, name='p2')


REC_CSV_TRANS = str.maketrans({
    '\n': ' ',
    '\r': ' ',
    '"':  None,
    '\'': None
})


@bp.route('/recommend', methods=['GET', 'POST'])
def recommend():
  data = {}
  state = 0

 
  try:
    award_types = db.query(select(AwardCategory.id, AwardCategory.category))
    data['award_types']=award_types
    branches = db.query(select(Group.id, Group.name).distinct().where(Group.accept_recommendations == True))  # noqa: E712
    data['branches'] = branches
    if request.method == 'POST':
        state = request.form.get('state', default=0, type=int)
        data["form"]=request.form
        data["formstate"] = state
        if state == 0 or state == 6:
            # first page of the form. Check if the person recommended already exists in the database
            if stripped(request.form, 'persona') is None:
                flash('You must specify a persona.', 'info')
            else:
                persona_search = normalize(stripped(request.form, 'persona'))
                origin = normalize(stripped(request.form, 'origin'))
                data['origin'] = origin
                if origin=="persona":
                    data['direct']=True
                    #persona_search = normalize(stripped(request.form, 'persona_search'))

                rst=db_search_persona(persona_search)
                data['matches'] = rst
                data['award_types'] = award_types
                data['branches'] = branches
                state = 1
        elif state == 1:
           #2nd page of the form: confirm the person in the db (or ask for name). Get type or recommendation and crown         
            data['persona_id'] = persona_id = request.form.get('persona', type=int)
            data['award_types'] = request.form.getlist('type', type=int)
            data['branch'] = request.form.getlist('branch')            
            if '2' in data['branch']:
                    addSCA = data['branch']
                    addSCA.append('1')  #add SCA level awards if Drachenwald is selected
                    data['branch'] = addSCA
                    
            if persona_id is None:
                data['persona'] = stripped(request.form, 'unknown')
                data['awards'] = []
                data['unawards']={}
                persona_id = -1
                data['persona_id']=persona_id
                data['route']="route1"
            else:
                data['persona_id']=persona_id
                data['route']="route2"
                data['persona'] = db.query(select(Persona.name).where(Persona.id == persona_id))[0][0]
                data['awards'] = db.query(
                    select(AwardType.name.label('award'), Award.date.label('date'), AwardType.precedence.label('precedence'))
                    .select_from(Award)
                    .join(same_person, Award.persona_id == same_person.id)
                    .join(Persona, Persona.person_id == same_person.person_id)
                    .join(Award.type)
                    .where(Persona.id == persona_id)
                    .order_by(Award.date, AwardType.name))
            # Branch ids are numbers; a choice of none fails here, as it did
            # when the list was written into the SQL as IN ().
            branch_ids = [int(b) for b in data['branch']]
            if not branch_ids:
                raise ValueError('No branch chosen')
            data['unawards'] = db.query(awards_to_recommend(persona_id, branch_ids, data['award_types']))
            data['unawards'] = { g: list(gi) for g, gi in
                    itertools.groupby(data['unawards'], lambda x: x.group_id)
                }
            
            data['in_op'] = persona_id != -1

            # removes the awards of similar level if already received
            #if 2 in data['unawards']:
            #    # omit AoA if they have any AoA-level awards
            #    # omit GoA if they have any GoA-level awards
            #    has_aoa = any(a[2] == 300 for a in data['awards'])
            #    has_goa = any(a[2] == 500 for a in data['awards'])
            #    data['unawards'][2] = [u for u in data['unawards'][2] if (not has_aoa or u[0] != 1) and (not has_goa or u[0] != 11)]

            crowns = dict(db.query(select(Group.id, Group.name).where(Group.id != 1, Group.id.in_(branch_ids))))
            data['sendto']=crowns

            state = 2
 
        elif state == 2:
            #process form details 
            your_forename = stripped(request.form, 'your_forename')
            your_surname = stripped(request.form, 'your_surname')
            your_persona = stripped(request.form, 'your_persona')
            your_email = stripped(request.form, 'your_email')

            persona = stripped(request.form, 'persona')
            persona_id = request.form.get('persona_id', type=int)


            time_served = stripped(request.form, 'time_served')
            gender = stripped(request.form, 'gender')
            branch = stripped(request.form, 'branch')
            
            person_id = None
            if (persona_id > 0):
                (person_id, gender) = db.query(select(Persona.person_id, Persona.pronouns).where(Persona.id == persona_id))[0]
                person_rst = db.query(
                    select(Person.surname, Person.forename, Region.name)
                    .outerjoin(Person.region)
                    .where(Person.id == person_id))[0]
                surname, forename, branch = person_rst
                
            awards = request.form.getlist('awards[]', type=int)
            crowns = request.form.getlist('crowns[]', type=int)
            recommendation = stripped(request.form, 'recommendation')

            events = stripped(request.form, 'events')

            scribe = stripped(request.form, 'scribe')
            scribe_email = stripped(request.form, 'scribe_email')

            # A choice of no Crown fails here, as it did with IN ().
            if not crowns:
                raise ValueError('No Crown chosen')
            crown_names = [n.name for n in db.query(select(Group.name).where(Group.id.in_(crowns)))]

            award_names = "No awards selected"
            award_names_rst = ["no awards selected"]
            if (len(awards) > 0):
                award_names_rst = [n.name for n in db.query(select(AwardType.name).where(AwardType.id.in_(awards)))]
                award_names= ', '.join(award_names_rst)

            data = {
                'your_forename': your_forename,
                'your_surname': your_surname,
                'your_persona': your_persona,
                'your_email': your_email,
                'persona': persona,
                'persona_id': persona_id,
                'person_id': person_id,
                'time_served': time_served,
                'gender': gender,
                'branch': branch,
                'awards': awards,
                'award_names': award_names,
                'crowns': crowns,
                'crown_names': crown_names,
                'recommendation': recommendation,
                'events': events,
                'scribe': scribe,
                'scribe_email': scribe_email,
                'awards_form':awards
            }
            #data['person_rst']=person_rst

            rec_sanitized = recommendation.translate(REC_CSV_TRANS)

            body_vars = {
                'your_forename': your_forename,
                'your_surname': your_surname,
                'your_persona': your_persona,
                'your_email': your_email,
                'persona': persona,
                'time_served': time_served,
                'award_names': award_names,
                'recommendation': recommendation,
                'recommendation_sanitized': rec_sanitized,
                'events': events,
                'scribe': scribe or '',
                'scribe_email': scribe_email or '',
                'date': datetime.date.today(),
                'gender': gender,
                'branch': branch,
                'added_to_sheet': 0
            }
           
            crowns = request.form.getlist('crowns[]', type=int)
            process_rec(body_vars,crowns,data,award_names_rst, persona_id, person_id)
            state = 4

    return render_template(
        'recommend_{}.html'.format(state),
        data=data
    )
  except sqlalchemy.exc.ProgrammingError as e:
      data["error"]=e
      return render_template('recommend_fail.html',data=data)

  except Exception as e:
      data["error"]=e
      return render_template('recommend_fail.html',data=data)
  data["hier"]="========================="
  return render_template('recommend_fail.html',data=data)


def awards_to_recommend(persona_id, branch_ids, categories):
    """Award types one can recommend persona_id for, from the chosen branches and categories.

    Society awards (group 1) are listed with Drachenwald's (group 2). An
    Award of Arms (id 1) is always offered. Awards the person already has
    are left out, unless they can be given again.
    """
    received = (
        select(AwardType.id)
        .select_from(Persona)
        .join(same_person, Persona.person_id == same_person.person_id)
        .join(Award, same_person.id == Award.persona_id)
        .join(Award.type)
        .where(Persona.id == persona_id)
        .subquery('a')
    )
    group_id = case((AwardType.group_id == 1, 2), else_=AwardType.group_id).label('group_id')
    return (
        select(AwardType.id, AwardType.name, group_id, AwardType.precedence, AwardType.tooltip)
        .outerjoin(received, AwardType.id == received.c.id)
        .where(
            or_(
                and_(AwardType.group_id.in_(branch_ids),
                     or_(AwardType.open == 1, AwardType.open.is_(None)),
                     AwardType.recommendable == True,  # noqa: E712
                     AwardType.category_id.in_(categories)),
                AwardType.id == 1),
            or_(received.c.id.is_(None), AwardType.repeatable == True))  # noqa: E712
        .order_by(group_id, AwardType.precedence, AwardType.name)
    )


def process_rec(body_vars, crowns, data, award_names_rst, persona_id, person_id):
    crown_emails = current_app.config['CROWN_EMAILS']
    crown_sheets = current_app.config['CROWN_SHEETS']

    to = [a for c in crowns for a in crown_emails[c]]
    sheets = [a for c in crowns for a in crown_sheets[c]]

    data['to'] = to
    data['sheets'] = sheets

    cred_info = current_app.config['GOOGLE_CRED']

    # The rows are only built when there is a sheet to write them to.
    rows = build_sheet_rows(body_vars, award_names_rst) if sheets else []
    updated_rows = google_services.append_to_sheets(cred_info, sheets, rows)
    if updated_rows is not None:
        body_vars['added_to_sheet'] = updated_rows

    body = build_email_body(body_vars)
    google_services.send_recommendation_email(cred_info, to, [body_vars['your_email']], body)
    data['body'] = body


def build_sheet_rows(body_vars, award_names):
    """One row per award, in the column order of the recommendation tracker."""
    return [
        [body_vars['persona'],
         '', #real name not available',
         body_vars['branch'],
         '',  #region
         award_name,
         len(award_names)>1, #multiple or single rec
         body_vars['date'].strftime("%Y-%m-%d"),
         body_vars['your_forename']+' '+body_vars['your_surname'],
         body_vars['your_persona'],
         body_vars['your_email'],
         '', #status
         body_vars['time_served'],
         body_vars['recommendation_sanitized'],
         '', #Royalty Notes
         '', #Awardee OP link
         body_vars['events'],
         body_vars['gender'],
         body_vars['scribe']+ ' ' + body_vars['scribe_email']
        ]
        for award_name in award_names
    ]


def build_email_body(body_vars):
    """The text of the email to the Crowns, wrapped at 72 characters."""
    body_fmt=""
    if body_vars['added_to_sheet']>0:
        body_fmt += "The recommendation below has been added to the Drachenwald recommendation tracker.\n"

    body_fmt += '''
{your_forename} {your_surname}
{your_persona}
{your_email}

Recommendation of {persona}
'''

    if body_vars['time_served']:
        body_fmt += '\nTime in the Society: {time_served}'

    if body_vars['gender']:
        body_fmt += '\nGender: {gender}'

    if body_vars['branch']:
        body_fmt += '\nBranch: {branch}'

    body_fmt += '''
For the following awards: {award_names}

{recommendation}
'''
    if body_vars['events']:
        body_fmt += '\nEvents: {events}'

    if body_vars['scribe'] or body_vars['scribe_email']:
        body_fmt += '\nSuggested scribe: {scribe} {scribe_email}'

    body_fmt += '''

========== Pasteable summary ==========
Date | Recommender's Real Name | Recommender's SCA Name | Recommender's Email Address | SCA Name | Time in the SCA | Gender | Local Group | Awards | Events Person Will Attend | Suggested Scribe Name | Suggested Scribe Email Address | Reason for Recommendation
{date}|{your_forename} {your_surname}|{your_persona}|{your_email}|{persona}|{time_served}|{gender}|{branch}|{award_names}|{events}|{scribe}|{scribe_email}|{recommendation_sanitized}
'''

    body = body_fmt.format(**body_vars)

    return '\n'.join(itertools.chain.from_iterable(textwrap.wrap(para, width=72) or [''] for para in body.split('\n'))).strip()
