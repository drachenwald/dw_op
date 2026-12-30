"""The public pages, their SQL run by MariaDB.

Expected values come from separate, simpler queries on the same data,
not from the queries under test.
"""

import pytest
from markupsafe import escape


def html_of(response):
    assert response.status_code == 200, response.get_data(as_text=True)[-2000:]
    return response.get_data(as_text=True)


def test_front_page_shows_date_of_last_update(client, sql):
    [(last_updated,)] = sql('SELECT max(last_updated) FROM awards')

    html = html_of(client.get('/'))

    # DATE_FORMAT's '%d %M %Y' in the SQL: day, month name, year.
    assert last_updated.strftime('%d %B %Y') in html


def test_persona_page_lists_their_awards(client, sql):
    awards = sql('''SELECT award_types.name, events.name FROM awards
                    JOIN personae ON awards.persona_id = personae.id
                    JOIN award_types ON awards.type_id = award_types.id
                    JOIN events ON awards.event_id = events.id
                    WHERE personae.name = :name''', name='íone')
    assert awards

    html = html_of(client.get('/persona/%C3%ADone'))

    for award, event in awards:
        assert escape(award) in html and escape(event) in html


def test_persona_search_matches_search_name(client, sql):
    # 'ionne' is only in íone's search_name, not in the name.
    response = client.post('/search', data={'persona': 'ionne'})

    assert response.status_code == 302
    assert response.headers['Location'] == '/persona/%C3%ADone'


MODERN = [
    ('Testlund', 'Anna', 'same page'),
    ('Testberg', 'Anne', 'seperate pages'),
    ('Testvik', 'Bo', 'seperate pages'),
    ('Testholm', 'Anja', "don't show"),
]


@pytest.mark.parametrize('form, expected', [
    ({'surname': 'test'}, ['Anna Testlund', 'Anne Testberg', 'Bo Testvik']),
    ({'forename': 'an'}, ['Anna Testlund', 'Anne Testberg']),
    ({'surname': 'test', 'forename': 'b'}, None),  # one match: redirects
])
def test_modern_name_search_lists_only_people_who_agreed(client, sql, form, expected):
    (region,), = sql('SELECT min(id) FROM regions')
    for surname, forename, consent in MODERN:
        sql("INSERT INTO people (id, surname, forename, region_id, consent)"
            " SELECT max(id) + 1, :surname, :forename, :region, :consent FROM people",
            surname=surname, forename=forename, region=region, consent=consent)

    response = client.post('/search', data=form)

    if expected is None:
        assert response.headers['Location'] == '/person/Testvik/Bo'
        return
    html = html_of(response)
    assert [name for name in expected if name in html] == expected
    assert 'Anja' not in html
    positions = [html.index(name) for name in expected]
    assert positions == sorted(positions)  # by forename, as the template sorts


def test_awards_search_for_several_types(client, sql):
    expected = sql('''SELECT DISTINCT cur.name FROM awards
                      JOIN personae ON awards.persona_id = personae.id
                      JOIN personae AS cur ON cur.person_id = personae.person_id AND cur.official = 1
                      JOIN events ON awards.event_id = events.id
                      WHERE awards.type_id IN (1, 4)''')
    assert len(expected) > 1

    html = html_of(client.post('/awards', data={'1': 'on', '4': 'on'}))

    for (name,) in expected:
        assert escape(name) in html


@pytest.mark.parametrize('path, check', [
    ('/date?begin=1985-01-01&end=2040-01-01', "SELECT DISTINCT personae.name FROM awards JOIN personae ON awards.persona_id = personae.id JOIN events ON awards.event_id = events.id WHERE date(awards.date) BETWEEN '1985-01-01' AND '2040-01-01'"),
    ('/award?award=Arms', "SELECT DISTINCT cur.name FROM awards JOIN award_types ON awards.type_id = award_types.id JOIN personae ON awards.persona_id = personae.id JOIN personae AS cur ON cur.person_id = personae.person_id AND cur.official = 1 JOIN events ON awards.event_id = events.id WHERE award_types.name = 'Award of Arms'"),
    ('/crown?crown_id=106', "SELECT DISTINCT personae.name FROM awards JOIN personae ON awards.persona_id = personae.id JOIN events ON awards.event_id = events.id WHERE awards.crown_id = 106"),
])
def test_award_lists(client, sql, path, check):
    expected = sql(check)
    assert expected

    html = html_of(client.get(path))

    for (name,) in expected:
        assert escape(name) in html


def test_order_of_precedence(client, sql):
    html = html_of(client.post('/op', data={'precedence': '100'}))

    assert 'Award of Arms' in html  # the heading of the 200 group
    [(name,)] = sql("SELECT name FROM personae WHERE name = 'John The Green'")
    assert name in html


def test_reigns(client, sql):
    [(sov1, sov2)] = sql("SELECT sov1, sov2 FROM reigns ORDER BY begin LIMIT 1")

    assert escape('%s and %s' % (sov1, sov2)) in html_of(client.get('/reigns'))


def test_armorial_shows_arms_on_file(client, sql):
    sql("UPDATE people SET emblazon = 'test-arms.png' WHERE id = (SELECT person_id FROM personae WHERE name = 'íone')")

    html = html_of(client.get('/armorial'))

    assert 'test-arms.png' in html
    assert 'href="/persona/%C3%ADone"' in html


def test_search_page_lists_crowns(client, sql):
    [(crown,)] = sql('SELECT name FROM crowns ORDER BY name LIMIT 1')

    assert escape(crown) in html_of(client.get('/search'))


def test_persona_without_an_official_one_can_be_found_and_shown(client, sql):
    # In the dev data, James is the only persona of a person, and not official.
    (official,), = sql("SELECT count(*) FROM personae AS p JOIN personae AS o"
                       " ON o.person_id = p.person_id AND o.official = 1 WHERE p.name = 'James'")
    assert official == 0

    html = html_of(client.post('/search', data={'persona': 'e'}))
    assert 'href="/persona/James"' in html

    assert client.post('/search', data={'persona': 'James'}).headers['Location'] == '/persona/James'
    assert '<title>James</title>' in html_of(client.get('/persona/James'))


def test_models_match_the_dev_schema(engine):
    # sql-init/ and dw_op/models.py describe the same tables. The models
    # also declare three links that the schema has no foreign key for.
    from dw_op import check_schema

    differences, unenforced = check_schema.compare(engine)

    assert differences == []
    assert unenforced == [
        'award_types.group_id -> groups.id',
        'personae.person_id -> people.id',
        'titles.persona_id -> personae.id',
    ]


@pytest.mark.parametrize('begin, end, where', [
    ('1985-1-1', '2040/01/01', "date >= '1985-01-01' AND date <= '2040-01-01'"),
    ('', '2010-01-01', "date <= '2010-01-01'"),
    ('2010-01-01', '', "date >= '2010-01-01'"),
])
def test_date_search_reads_typed_dates_and_open_ends(client, sql, begin, end, where):
    # Only awards with a valid date: the dev data has one with 2022-01-32.
    (expected,), = sql("SELECT count(*) FROM awards WHERE date REGEXP '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'"
                       " AND date != '2022-01-32' AND " + where)

    html = html_of(client.get('/date', query_string={'begin': begin, 'end': end}))

    assert html.count('<td><a href="/persona/') == expected > 0
