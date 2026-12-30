"""The recommend form and the Signet backlog, their SQL run by MariaDB.

Google is replaced by a fake that records what would have been sent.
"""

import pytest
from markupsafe import escape
from sqlalchemy import create_engine, text


@pytest.fixture
def google(app, monkeypatch):
    app.config.update(
        GOOGLE_CRED={'client_email': 'svc@example.org'},
        CROWN_EMAILS={2: ['crown@example.org'], 5: ['nordmark@example.org']},
        CROWN_SHEETS={2: ['SHEET-DW'], 5: []},
    )
    sent = {'sheets': [], 'emails': []}
    monkeypatch.setattr('dw_op.google_services.append_to_sheets',
                        lambda cred, sheet_ids, rows: sent['sheets'].append((sheet_ids, rows)) or (len(rows) if sheet_ids else None))
    monkeypatch.setattr('dw_op.google_services.send_recommendation_email',
                        lambda cred, to, cc, body: sent['emails'].append({'to': to, 'cc': cc, 'body': body}))
    return sent


def test_step_0_finds_persona_by_search_name(client):
    html = client.post('/recommend', data={'state': '0', 'persona': 'ionne', 'origin': 'recommend'}).get_data(as_text=True)

    assert 'íone' in html


def test_step_1_lists_awards_to_recommend(client, sql):
    [(persona_id,)] = sql("SELECT id FROM personae WHERE name = 'John The Green'")

    response = client.post('/recommend', data={'state': '1', 'persona': str(persona_id), 'type': ['1', '2'], 'branch': ['2', '5']})

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert '<h2>John The Green</h2>' in html
    assert 'name="awards[]"' in html
    for (crown,) in sql('SELECT name FROM groups WHERE id IN (2, 5)'):
        assert escape(crown) in html


def test_step_2_sends_to_the_chosen_crowns(client, sql, google):
    [(persona_id,)] = sql("SELECT id FROM personae WHERE name = 'John The Green'")
    award_names = [n for (n,) in sql('SELECT name FROM award_types WHERE id IN (1, 4) ORDER BY id')]

    response = client.post('/recommend', data={
        'state': '2', 'persona': 'John The Green', 'persona_id': str(persona_id),
        'your_forename': 'Anna', 'your_surname': 'Smith', 'your_persona': 'Lady Anna',
        'your_email': 'anna@example.org', 'awards[]': ['1', '4'], 'crowns[]': ['2', '5'],
        'recommendation': 'Good.', 'events': 'Coronation', 'scribe': '', 'scribe_email': '',
    })

    assert response.status_code == 200
    [email] = google['emails']
    assert email['to'] == ['crown@example.org', 'nordmark@example.org']
    assert email['cc'] == ['anna@example.org']
    assert 'Recommendation of John The Green' in email['body']
    [(sheet_ids, rows)] = google['sheets']
    assert sheet_ids == ['SHEET-DW']
    assert sorted(r[4] for r in rows) == sorted(award_names)


def test_backlog_shows_open_scrolls(logged_in, sql):
    # scribes.id has no auto-increment in the dev schema.
    sql("INSERT INTO scribes (id, name) SELECT max(id) + 1, 'Integration Test Scribe' FROM scribes")
    sql('''UPDATE awards SET scroll_status_id = 1,
               scribe_id = (SELECT id FROM scribes WHERE name = 'Integration Test Scribe')
           WHERE id = (SELECT min(id) FROM awards)''')

    html = logged_in.get('/signet/backlog').get_data(as_text=True)

    assert 'Integration Test Scribe' in html


def test_rows_a_test_writes_are_not_seen_outside_it(sql, db_config, engine):
    sql("INSERT INTO scribes (id, name) SELECT max(id) + 1, 'Never Committed' FROM scribes")

    with create_engine(engine.url).connect() as other:
        count = other.execute(text("SELECT count(*) FROM scribes WHERE name = 'Never Committed'")).scalar()
    assert count == 0
