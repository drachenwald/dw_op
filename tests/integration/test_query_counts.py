"""How many SQL statements each page sends to the database.

A page that suddenly runs more queries, for example one per row, fails
here. When a change means to alter a count, update the number below.
"""

import pytest

JOHN = "SELECT id FROM personae WHERE name = 'John The Green'"

PAGES = [
    # method, path, form data, expected status, queries
    ('GET', '/', None, 200, 1),
    ('GET', '/privacy', None, 200, 0),
    ('GET', '/healthz', None, 200, 1),
    ('GET', '/search', None, 200, 2),
    ('GET', '/awards', None, 200, 9),
    ('POST', '/awards', {'1': 'on', '2': 'on'}, 200, 10),
    ('GET', '/persona/John%20The%20Green', None, 200, 6),
    ('GET', '/date?begin=1985-01-01&end=2040-01-01', None, 200, 1),
    ('GET', '/award?award=Arms', None, 200, 1),
    ('GET', '/crown?crown_id=2', None, 200, 2),
    ('POST', '/op', {'precedence': '100'}, 200, 1),
    ('GET', '/reigns', None, 200, 2),
    ('GET', '/armorial', None, 200, 1),
    ('POST', '/search', {'persona': 'John The Green'}, 302, 1),
    ('POST', '/search', {'persona': 'o'}, 200, 1),
    ('POST', '/search', {'surname': 'a'}, 200, 1),
    ('POST', '/search', {'crown': '2'}, 302, 0),
    ('GET', '/recommend', None, 200, 2),
    ('POST', '/recommend', {'state': '0', 'persona': 'John', 'origin': 'recommend'}, 200, 3),
    ('POST', '/recommend', {'state': '1', 'persona': JOHN, 'type': ['1', '2'], 'branch': ['2']}, 200, 6),
    ('GET', '/signet/backlog', None, 200, 1),
]


def _id(page):
    method, path, data = page[:3]
    return '%s %s %s' % (method, path, sorted(data) if data else '')


@pytest.mark.parametrize('method, path, data, status, expected', PAGES, ids=[_id(p) for p in PAGES])
def test_page_runs_a_fixed_number_of_queries(logged_in, sql, count_queries, method, path, data, status, expected):
    if data and data.get('persona') == JOHN:
        data = dict(data, persona=str(sql(JOHN)[0][0]))
    responses = []

    def request():
        if method == 'GET':
            response = logged_in.get(path)
        else:
            response = logged_in.post(path, data=data)
        responses.append(response)
        return response

    statements = count_queries(request)

    assert responses[0].status_code == status
    assert len(statements) == expected, '\n\n'.join(statements)


def test_persona_page_runs_as_many_queries_however_many_awards(client, sql, count_queries):
    (persona_id,), = sql("SELECT id FROM personae WHERE name = 'Eduard'")
    before = count_queries(lambda: client.get('/persona/Eduard'))

    added = sql(
        "INSERT INTO awards (type_id, persona_id, crown_id, event_id, date)"
        " SELECT t.id, a.persona_id, a.crown_id, a.event_id, CONCAT(2000 + t.id, '-01-01')"
        " FROM awards a JOIN award_types t ON t.id BETWEEN 1 AND 20"
        " WHERE a.persona_id = :persona_id",
        persona_id=persona_id)
    after = count_queries(lambda: client.get('/persona/Eduard'))

    assert added >= 10
    assert len(after) == len(before)
