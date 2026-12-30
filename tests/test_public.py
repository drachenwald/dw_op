"""Public pages, run against the fake database from conftest.py."""

import pytest

AWARD_ROW = ('Aelfwynn', 'Award of Arms', '2020-05-01', 'Erik & Ingrid', 'Coronation')


def test_front_page_shows_last_updated_and_nav_links(client, db):
    db.on('DATE_FORMAT', [('01 May 2020',)])

    response = client.get('/')

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '01 May 2020' in html
    for path in ('/awards', '/op', '/reigns', '/armorial', '/recommend', '/search', '/privacy'):
        assert 'href="%s"' % path in html
    assert db.closed


def test_front_page_without_any_update_date(client, db):
    db.on('DATE_FORMAT', [(None,)])

    response = client.get('/')

    assert 'unknown date' in response.get_data(as_text=True)


def test_privacy(client):
    assert client.get('/privacy').status_code == 200


def test_persona_page(client, db):
    db.on('WHERE personae.name = :name',
          [(7, 1, 'Nordmark', 'Azure, a bear Or', 'bear.png', 'she/her', 'Lady', '', 0)])
    db.on('AND official = 1', [(70, 'Aelfwynn')])
    db.on('AND id != :official_id', [('Old Name',)], columns='name')
    db.on('select title from titles', [('Baroness',)], columns='title')
    db.on('Limit 1', [AWARD_ROW + (300,)], columns='persona award date crown event precedence')
    db.on('WHERE p1.name = :name ORDER BY awards.date', [AWARD_ROW + (300,)], columns='persona award date crown event precedence')

    response = client.get('/persona/Aelfwynn%20of%20the%20Hills')

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Lady Aelfwynn' in html
    assert 'Also known as: Old Name' in html
    assert 'Alternative title(s): Baroness' in html
    assert 'Coronation' in html  # from the list of awards
    assert '/static/images/arms/bear.png' in html
    assert 'action="/recommend"' in html
    assert db.params_for('WHERE personae.name = :name') == [{'name': 'Aelfwynn of the Hills'}]


def test_person_page(client, db):
    db.on('people.surname = :surname', [AWARD_ROW[1:]], columns='award date crown event')

    response = client.get('/person/Smith/Anna')

    assert response.status_code == 200
    assert db.params_for('people.surname = :surname')[0] == {'surname': 'Smith', 'forename': 'Anna'}


def test_awards_lists_award_types_by_group(client, db):
    db.on('FROM award_types WHERE group_id IN', [(1, 'Award of Arms', 1), (14, 'Order of the Panache', 2)],
          columns='id name group_id')

    html = client.get('/awards').get_data(as_text=True)

    assert 'Award of Arms' in html and 'Order of the Panache' in html
    assert html.index('Award of Arms') < html.index('Drachenwald awards') < html.index('Order of the Panache')
    assert len(db.queries) == 1
    assert db.params_for('group_id IN') == [{'groups': [1, 2, 27, 3, 4, 5, 25, 30, 42]}]


def test_awards_post_without_choice_asks_for_one(client, db):
    response = client.post('/awards', data={})

    assert 'Please choose at least one award type.' in response.get_data(as_text=True)


def test_awards_post_queries_chosen_types(client, db):
    db.on('award_types.id IN', [AWARD_ROW], columns='persona award date crown event')

    response = client.post('/awards', data={'3': 'on', '11': 'on', 'junk': 'on'})

    assert response.status_code == 200
    assert 'Aelfwynn' in response.get_data(as_text=True)
    assert db.params_for('award_types.id IN') == [{'type_ids': [3, 11]}]


def test_date(client, db):
    db.on('date(awards.date)', [AWARD_ROW], columns='persona award date crown event')

    response = client.get('/date?begin=2020-01-01&end=2020-12-31')

    assert response.status_code == 200
    assert 'href="/persona/Aelfwynn"' in response.get_data(as_text=True)
    assert db.params_for('date(awards.date)') == [{'begin': '2020-01-01', 'end': '2020-12-31'}]


def test_award(client, db):
    db.on('award_types.name LIKE', [AWARD_ROW], columns='persona award date crown event')

    response = client.get('/award?award=Arms')

    assert response.status_code == 200
    assert db.params_for('award_types.name LIKE') == [{'award': '%Arms%'}]


def test_crown(client, db):
    db.on('SELECT name FROM crowns', [('Erik & Ingrid',)])
    db.on('WHERE crowns.id = :crown_id', [AWARD_ROW], columns='persona award date crown event')

    response = client.get('/crown?crown_id=4')

    assert response.status_code == 200
    assert 'Erik &amp; Ingrid' in response.get_data(as_text=True)


def test_op_groups_by_precedence(client, db):
    db.on('award_types.precedence >= :min_precedence', [('Duke Bjorn', '1999-01-01', 1000), ('Lady Anna', '2001-01-01', 200)], columns='persona date precedence')

    response = client.post('/op', data={'precedence': '100'})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Duchy' in html and 'Award of Arms' in html
    assert 'href="/persona/Duke%20Bjorn"' in html
    assert db.params_for('award_types.precedence >= :min_precedence') == [{'min_precedence': 100}]


def test_reigns(client, db):
    db.on("date(begin) < date('1993-06-05')", [('Erik and Ingrid', '1990-01-01', '1990-06-01')], columns='sovereigns begin end')
    db.on("date(begin) >= date('1993-06-05')", [('Bjorn and Anna', '2000-01-01', '2000-06-01')], columns='sovereigns begin end')

    html = client.get('/reigns').get_data(as_text=True)

    assert 'Erik and Ingrid' in html and 'Bjorn and Anna' in html


def test_armorial(client, db):
    db.on('people.emblazon IS NOT NULL', [('Aelfwynn', 'bear.png')], columns='name emblazon')

    response = client.get('/armorial')

    assert response.status_code == 200
    assert 'href="/persona/Aelfwynn"' in response.get_data(as_text=True)


def test_search_form(client, db):
    db.on('DATE_FORMAT', [('01 May 2020',)])
    db.on('FROM crowns ORDER BY name', [(4, 'Erik & Ingrid')], columns='id name')

    response = client.get('/search')

    assert response.status_code == 200
    assert 'Erik &amp; Ingrid' in response.get_data(as_text=True)


def test_search_persona_single_match_redirects(client, db):
    db.on('p.search_name LIKE', [(70, 'Aelfwynn', 7, None)], columns='id name person_id alt_names')

    response = client.post('/search', data={'persona': 'aelf'})

    assert response.status_code == 302
    assert response.headers['Location'] == '/persona/Aelfwynn'


def test_search_persona_many_matches_lists_them(client, db):
    db.on('p.search_name LIKE', [(70, 'Aelfwynn', 7, None), (80, 'Aelfric', 8, 'Old Name')], columns='id name person_id alt_names')

    response = client.post('/search', data={'persona': 'aelf'})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Aelfwynn' in html and 'Aelfric' in html


def test_search_modern_name_single_match_redirects(client, db):
    db.on('FROM people', [(7, 'Smith', 'Anna')], columns='id surname forename')

    response = client.post('/search', data={'surname': 'smi', 'forename': 'ann'})

    assert response.headers['Location'] == '/person/Smith/Anna'
    (params,) = db.params_for('FROM people')
    assert sorted(params.values(), key=str) == ['%ann%', '%smi%', ['seperate pages', 'same page']]


@pytest.mark.parametrize('form, patterns', [
    ({'surname': 'smi'}, ['%smi%']),
    ({'forename': 'ann'}, ['%ann%']),
])
def test_search_modern_name_by_one_field(client, db, form, patterns):
    db.on('FROM people', [(7, 'Smith', 'Anna'), (8, 'Smithson', 'Anne')], columns='id surname forename')

    html = client.post('/search', data=form).get_data(as_text=True)

    assert 'Smithson' in html
    (params,) = db.params_for('FROM people')
    assert [v for v in params.values() if isinstance(v, str)] == patterns


def test_search_by_date_redirects(client, db):
    response = client.post('/search', data={'begin': '2020-01-01', 'end': '2020-12-31'})

    assert response.headers['Location'] == '/date?begin=2020-01-01&end=2020-12-31'


def test_search_by_crown_and_award_redirect(client, db):
    assert client.post('/search', data={'crown': '4'}).headers['Location'] == '/crown?crown_id=4'
    assert client.post('/search', data={'award': 'Arms'}).headers['Location'] == '/award?award=Arms'


def test_search_with_two_kinds_of_search_shows_error(client, db):
    db.on('DATE_FORMAT', [('01 May 2020',)])

    response = client.post('/search', data={'persona': 'aelf', 'award': 'Arms'})

    assert response.status_code == 200
    assert 'Choose a single type of search.' in response.get_data(as_text=True)
