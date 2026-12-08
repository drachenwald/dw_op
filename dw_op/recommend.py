"""The public award recommendation form, and sending it on to the Crowns."""

import base64
import datetime
import itertools
import textwrap
from email.message import EmailMessage

import mysql.connector
from flask import Blueprint, current_app, flash, render_template, request
from google.oauth2 import service_account
from googleapiclient.discovery import build

from dw_op.db import do_query, do_query_value, get_db
from dw_op.search import db_search_persona, normalize, stripped

bp = Blueprint('recommend', __name__)


REC_CSV_TRANS = str.maketrans({
    '\n': ' ',
    '\r': ' ',
    '"':  None,
    '\'': None
})


@bp.route('/recommend', methods=['GET', 'POST'])
def recommend():
  c = get_db().cursor()
  data = {}
  state = 0

 
  try:
    award_types = do_query(c, "SELECT id, category FROM award_categories")
    data['award_types']=award_types
    branches = do_query(c, 'SELECT DISTINCT id, name FROM groups WHERE accept_recommendations = 1')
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
                c = get_db().cursor()
                data['origin'] = origin
                if origin=="persona":
                    data['direct']=True
                    #persona_search = normalize(stripped(request.form, 'persona_search'))

                rst=db_search_persona(c,persona_search)
                data['matches'] = rst
                data['award_types'] = award_types
                data['branches'] = branches
                state = 1
        elif state == 1:
           #2nd page of the form: confirm the person in the db (or ask for name). Get type or recommendation and crown         
            c = get_db().cursor()
            data['persona_id'] = persona_id = request.form.get('persona', type=int)
            data['award_types'] = request.form.getlist('type')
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
                data['persona'] = do_query_value(c, 'SELECT name FROM personae WHERE id =  %s', persona_id)
                data['awards'] = do_query(c, 'SELECT award_types.name, awards.date, award_types.precedence FROM personae AS p1 JOIN personae AS p2 ON p1.person_id = p2.person_id JOIN awards ON p2.id = awards.persona_id JOIN award_types ON awards.type_id = award_types.id  WHERE p1.id = %s ORDER BY awards.date, award_types.name', persona_id)
            unawards_query = '''SELECT award_types.id, award_types.name, CASE award_types.group_id WHEN 1 THEN 2 ELSE award_types.group_id END AS group_id, award_types.precedence, tooltip
                                FROM award_types 
                                    LEFT JOIN (SELECT award_types.id 
                                               FROM personae AS p1 
                                                    JOIN personae AS p2 ON p1.person_id = p2.person_id 
                                                    JOIN awards ON p2.id = awards.persona_id 
                                                    JOIN award_types ON awards.type_id = award_types.id WHERE p1.id = %s) AS a ON award_types.id = a.id 
                                WHERE (award_types.group_id IN (%s) 
                                      AND (award_types.open = 1 OR award_types.open IS NULL) 
                                      AND recommendable = 1
                                      AND award_types.category_id in ("%s") OR (award_types.id = 1))
                                      AND (a.id IS NULL OR repeatable = 1) -- don't recommend awards that the person already have unless they can be handed out multiple times
                        		ORDER BY group_id, award_types.precedence, award_types.name''' % (persona_id, ','.join(data['branch']), '","'.join(data['award_types']))
            data['unawards_query']=unawards_query
            data['unawards'] = do_query(c, unawards_query)
            data['unawards'] = { g: list(gi) for g, gi in
                    itertools.groupby(data['unawards'], lambda x: x[2])
                }
            
            data['in_op'] = persona_id != -1

            # removes the awards of similar level if already received
            #if 2 in data['unawards']:
            #    # omit AoA if they have any AoA-level awards
            #    # omit GoA if they have any GoA-level awards
            #    has_aoa = any(a[2] == 300 for a in data['awards'])
            #    has_goa = any(a[2] == 500 for a in data['awards'])
            #    data['unawards'][2] = [u for u in data['unawards'][2] if (not has_aoa or u[0] != 1) and (not has_goa or u[0] != 11)]

            crowns = dict(do_query(c, 'SELECT id, name FROM groups WHERE id != 1 AND id IN (%s)' % ','.join(data['branch'])))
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
                (person_id, gender) = do_query(c, 'select person_id, pronouns from personae where id = %s', persona_id)[0]
                person_rst = do_query(c, 'select surname, forename, r.name from people p left join regions r on p.region_id = r.id where p.id = %s', person_id)[0] 
                surname, forename, branch = person_rst
                
            awards = request.form.getlist('awards[]', type=int)
            crowns = request.form.getlist('crowns[]', type=int)
            recommendation = stripped(request.form, 'recommendation')

            events = stripped(request.form, 'events')

            scribe = stripped(request.form, 'scribe')
            scribe_email = stripped(request.form, 'scribe_email')

            c = get_db().cursor()
            crown_names = [n[0] for n in do_query(c, 'SELECT name FROM groups WHERE id IN ({})'.format(','.join(['%s'] * len(crowns))), *crowns)]

            award_names = "No awards selected"
            award_names_rst = ["no awards selected"]
            if (len(awards) > 0):
                award_names_rst = [n[0] for n in do_query(c, 'SELECT name FROM award_types WHERE id IN ({})'.format(','.join(['%s'] * len(awards))), *awards)]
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
  except mysql.connector.errors.ProgrammingError as e:
      data["error"]=e
      return render_template('recommend_fail.html',data=data)

  except Exception as e:
      data["error"]=e
      return render_template('recommend_fail.html',data=data)
  data["hier"]="========================="
  return render_template('recommend_fail.html',data=data)


def process_rec(body_vars, crowns, data, award_names_rst, persona_id, person_id):

            crown_emails = current_app.config['CROWN_EMAILS']
            crown_sheets = current_app.config['CROWN_SHEETS']

            to = [a for c in crowns for a in crown_emails[c]]
            sheets = [a for c in crowns for a in crown_sheets[c]]
            
            data['to']=to
            data['sheets']=sheets
            #write to sheet
            scopes = ['https://www.googleapis.com/auth/cloud-platform', 'https://www.googleapis.com/auth/spreadsheets']

            cred_info = current_app.config['GOOGLE_CRED']
            
            credentials = service_account.Credentials.from_service_account_info(info=cred_info, scopes=scopes)
            service = build('sheets', 'v4', credentials=credentials)
        
            for sheet_id in sheets:
                tab_id="staging"
                sheet = service.spreadsheets()
    
                result = sheet.values().get(spreadsheetId=sheet_id,
                                          range=tab_id).execute()
                values = result.get('values', [])
                
                data['values']=values 
                rec_data=[]
                
                for r in award_names_rst: 
                    rec_data.append([body_vars['persona'],
                            '', #real name not available',
                             body_vars['branch'],
                             '',  #region
                             r,
                             len(award_names_rst)>1, #multiple or single rec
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
                           ])
                range_db = tab_id + "!A1"
                value_input_option = "RAW"
                insert_data_option = "INSERT_ROWS"
    
                # This is the 'value_range_body' or JSON
                value_range_body = {
                            "majorDimension": "ROWS",
                            "values": rec_data,
                            }
    
                req = sheet.values().append(spreadsheetId=sheet_id, 
                                                             range=range_db, 
                                                             valueInputOption=value_input_option, 
                                                             insertDataOption=insert_data_option, 
                                                             body=value_range_body)
                response = req.execute()
    
                data['response']=response
                body_vars["added_to_sheet"]=response['updates']['updatedRows']
                
           
            #send email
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

            body = '\n'.join(itertools.chain.from_iterable(textwrap.wrap(para, width=72) or [''] for para in body.split('\n'))).strip()


            scopes = ['https://www.googleapis.com/auth/gmail.send', 'https://www.googleapis.com/auth/gmail.compose']
            cred_info = current_app.config['GOOGLE_CRED']
            
            credentials = service_account.Credentials.from_service_account_info(info=cred_info, scopes=scopes)
            service = build('gmail', 'v1', credentials=credentials.with_subject('recommendations@drachenwald.sca.org'))
            message = EmailMessage()
            message.set_content(body)
            message['To'] = to
            #message['To'] = [body_vars["your_email"]]
            message['Cc'] = [body_vars["your_email"]]
            message['From']= cred_info["client_email"]
            message['Subject'] = 'Recommendation'
            
            encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
            create_message = {
                        'raw': encoded_message
                }
            # pylint: disable=E1101
            
            send_message = (service.users().messages().send
                                (userId="me", body=create_message).execute())
            data["body"] = body
 
