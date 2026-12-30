"""The recommend form, on the sample data, with Google replaced by a fake."""

import datetime

import pytest

from dw_op import recommend


def test_start_page(client, db):
    response = client.get('/recommend')

    assert response.status_code == 200
    assert 'Award Recommendation' in response.get_data(as_text=True)


def test_step_0_requires_a_persona(client, db):
    response = client.post('/recommend', data={'state': '0', 'persona': ' ', 'origin': 'recommend'})

    assert response.status_code == 200
    assert 'You must specify a persona.' in response.get_data(as_text=True)


def test_step_0_searches_normalized_name(client, db):
    response = client.post('/recommend', data={'state': '0', 'persona': 'Ælfwynn', 'origin': 'recommend'})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'value="70"' in html
    assert '(also known as Old Name)' in html
    assert 'Service' in html and 'Nordmark' in html  # categories and branches to choose from
    assert 'name="branch" type="checkbox" value="2"' in html
    assert 'name="branch" type="checkbox" value="1"' not in html  # Society takes no recommendations


def test_step_1_known_persona_lists_awards_to_recommend(client, db):
    response = client.post('/recommend', data={'state': '1', 'persona': '70', 'type': ['1'], 'branch': ['2']})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<h2>Aelfwynn</h2>' in html
    assert '<span>Award of Arms</span>' in html  # awards they already have
    assert 'id="award_14"' in html and 'For arts' in html  # Panache: Arts & Sciences
    assert 'id="award_1"' not in html  # has it already, and it is not repeatable
    assert 'id="crown_2"' in html and 'id="crown_1"' not in html


def test_step_1_ignores_category_ids_that_are_not_numbers(client, db):
    response = client.post('/recommend', data={'state': '1', 'unknown': 'New Person', 'type': ['1', 'x'], 'branch': ['2']})

    html = response.get_data(as_text=True)
    assert 'id="award_14"' in html
    assert 'id="award_1"' in html  # an Award of Arms is always offered to someone new


def test_step_1_without_a_branch_goes_no_further(client, db):
    response = client.post('/recommend', data={'state': '1', 'unknown': 'New Person', 'type': ['1']})

    assert 'id="crown_' not in response.get_data(as_text=True)
    assert 'id="award_' not in response.get_data(as_text=True)


def test_step_1_unknown_persona(client, db):
    response = client.post('/recommend', data={'state': '1', 'unknown': 'New Person', 'type': ['1'], 'branch': ['5']})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<h2>New Person</h2>' in html
    assert 'id="crown_5"' in html


def test_step_0_from_persona_page_looks_up_by_id(client, db):
    # The button on a persona page sends the persona id and origin=persona.
    response = client.post('/recommend', data={'state': '0', 'persona': '71', 'origin': 'persona'})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'value="70"' in html  # the official persona of the same person
    assert 'value="80"' not in html


# Step 2: the email text, the sheet rows, and sending them on.

BODY_VARS = {
    'your_forename': 'Anna', 'your_surname': 'Smith', 'your_persona': 'Lady Anna',
    'your_email': 'anna@example.org', 'persona': 'Aelfwynn', 'time_served': '5 years',
    'award_names': 'Award of Arms, Panache', 'recommendation': 'She "taught" us.',
    'recommendation_sanitized': 'She taught us.', 'events': 'Coronation',
    'scribe': 'Bo', 'scribe_email': 'bo@example.org', 'date': datetime.date(2026, 12, 30),
    'gender': 'she/her', 'branch': 'Nordmark', 'added_to_sheet': 0,
}


def test_email_body_with_every_field():
    assert recommend.build_email_body(dict(BODY_VARS, added_to_sheet=1)) == '''\
The recommendation below has been added to the Drachenwald
recommendation tracker.

Anna Smith
Lady Anna
anna@example.org

Recommendation of Aelfwynn

Time in the Society: 5 years
Gender: she/her
Branch: Nordmark
For the following awards: Award of Arms, Panache

She "taught" us.

Events: Coronation
Suggested scribe: Bo bo@example.org

========== Pasteable summary ==========
Date | Recommender's Real Name | Recommender's SCA Name | Recommender's
Email Address | SCA Name | Time in the SCA | Gender | Local Group |
Awards | Events Person Will Attend | Suggested Scribe Name | Suggested
Scribe Email Address | Reason for Recommendation
2026-12-30|Anna Smith|Lady Anna|anna@example.org|Aelfwynn|5
years|she/her|Nordmark|Award of Arms,
Panache|Coronation|Bo|bo@example.org|She taught us.'''


def test_email_body_leaves_out_empty_optional_lines():
    body = recommend.build_email_body(dict(
        BODY_VARS, time_served=None, gender=None, branch=None, events=None, scribe='', scribe_email=''))

    assert body.startswith('Anna Smith\n')
    for label in ('tracker', 'Time in the Society:', 'Gender:', 'Branch:', 'Events:', 'Suggested scribe:'):
        assert label not in body


def test_email_body_wraps_long_lines_at_72():
    body = recommend.build_email_body(dict(BODY_VARS, recommendation='word ' * 100))

    assert max(len(line) for line in body.splitlines()) <= 72


def test_sheet_rows_one_per_award_in_tracker_column_order():
    rows = recommend.build_sheet_rows(BODY_VARS, ['Award of Arms', 'Panache'])

    assert rows == [
        ['Aelfwynn', '', 'Nordmark', '', award, True, '2026-12-30', 'Anna Smith', 'Lady Anna',
         'anna@example.org', '', '5 years', 'She taught us.', '', '', 'Coronation', 'she/her',
         'Bo bo@example.org']
        for award in ('Award of Arms', 'Panache')
    ]
    assert recommend.build_sheet_rows(BODY_VARS, ['Panache'])[0][5] is False


class FakeGoogle:
    def __init__(self, updated_rows):
        self.updated_rows = updated_rows
        self.appended = []
        self.sent = []

    def append_to_sheets(self, cred_info, sheet_ids, rows):
        self.appended.append((sheet_ids, rows))
        return self.updated_rows if sheet_ids else None

    def send_recommendation_email(self, cred_info, to, cc, body):
        self.sent.append({'to': to, 'cc': cc, 'body': body})


@pytest.fixture
def google(monkeypatch, app):
    app.config.update(
        GOOGLE_CRED={'client_email': 'svc@example.org'},
        CROWN_EMAILS={2: ['crown@example.org'], 5: ['nordmark@example.org', 'herald@example.org']},
        CROWN_SHEETS={2: ['SHEET-DW'], 5: []},
    )
    fake = FakeGoogle(updated_rows=1)
    monkeypatch.setattr('dw_op.google_services.append_to_sheets', fake.append_to_sheets)
    monkeypatch.setattr('dw_op.google_services.send_recommendation_email', fake.send_recommendation_email)
    return fake


STEP_2_FORM = {
    'state': '2', 'persona': 'New Person', 'persona_id': '-1',
    'your_forename': 'Anna', 'your_surname': 'Smith', 'your_persona': 'Lady Anna',
    'your_email': 'anna@example.org', 'time_served': '5 years', 'gender': 'she/her',
    'branch': 'Nordmark', 'awards[]': ['14'], 'recommendation': 'She taught us.',
    'events': 'Coronation', 'scribe': '', 'scribe_email': '',
}


def test_step_2_writes_to_sheets_and_emails_the_crowns(client, db, google):

    response = client.post('/recommend', data=dict(STEP_2_FORM, **{'crowns[]': ['2']}))

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Recommendation of New Person' in html
    assert google.appended == [(['SHEET-DW'], recommend.build_sheet_rows(
        dict(BODY_VARS, persona='New Person', award_names='Order of the Panache', recommendation='She taught us.',
             scribe='', scribe_email='', date=datetime.date.today()),
        ['Order of the Panache']))]
    [email] = google.sent
    assert email['to'] == ['crown@example.org']
    assert email['cc'] == ['anna@example.org']
    assert email['body'].startswith('The recommendation below has been added')
    assert 'For the following awards: Order of the Panache' in email['body']


def test_step_2_with_two_crowns_and_no_sheet_for_one(client, db, google):

    response = client.post('/recommend', data=dict(STEP_2_FORM, **{'crowns[]': ['2', '5']}))

    assert response.status_code == 200
    assert google.appended[0][0] == ['SHEET-DW']
    assert google.sent[0]['to'] == ['crown@example.org', 'nordmark@example.org', 'herald@example.org']


def test_step_2_without_any_sheet_sends_email_only(client, db, google):

    response = client.post('/recommend', data=dict(STEP_2_FORM, **{'crowns[]': ['5']}))

    assert response.status_code == 200
    assert google.appended == [([], [])]
    assert not google.sent[0]['body'].startswith('The recommendation below has been added')


def test_step_2_known_persona_uses_their_pronouns_and_region(client, db, google):
    response = client.post('/recommend', data=dict(STEP_2_FORM, persona='Aelfric', persona_id='80', **{'crowns[]': ['2']}))

    assert response.status_code == 200
    body = google.sent[0]['body']
    assert 'Gender: they/them' in body
    assert 'Branch: Insulae Draconis' in body


def test_step_2_without_a_crown_sends_nothing(client, db, google):
    response = client.post('/recommend', data=STEP_2_FORM)

    assert 'Recommendation of' not in response.get_data(as_text=True)
    assert google.appended == [] and google.sent == []


def test_step_2_names_the_chosen_crowns_and_awards(client, db, google):
    response = client.post('/recommend', data=dict(STEP_2_FORM, **{'awards[]': ['14', '1'], 'crowns[]': ['2', '5']}))

    assert response.status_code == 200
    body = google.sent[0]['body']
    awards = body.split('For the following awards: ')[1].split('\n')[0]
    assert sorted(awards.split(', ')) == ['Award of Arms', 'Order of the Panache']


def test_step_0_finds_a_persona_without_an_official_one(client, db):
    from dw_op.models import Person, Persona
    db.add(Person(id=12, region_id=1))
    db.add(Persona(id=120, name='James', person_id=12, official=0, search_name='James'))

    response = client.post('/recommend', data={'state': '0', 'persona': 'James', 'origin': 'recommend'})

    assert response.status_code == 200
    assert 'value="120"' in response.get_data(as_text=True)
