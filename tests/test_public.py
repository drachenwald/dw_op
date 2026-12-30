"""Public pages, run against the sample data in an SQLite database."""

import pytest

from dw_op.models import Award, Person, Persona


def html_of(response):
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


def test_front_page_shows_last_updated_and_nav_links(client, db):
    html = html_of(client.get('/'))

    assert '01 May 2020' in html
    for path in ('/awards', '/op', '/reigns', '/armorial', '/recommend', '/search', '/privacy'):
        assert 'href="%s"' % path in html
    assert db.closed == 1  # the connection went back after the request


def test_front_page_without_any_update_date(client, db):
    db.execute('UPDATE awards SET last_updated = NULL')

    assert 'unknown date' in html_of(client.get('/'))


def test_privacy(client):
    assert client.get('/privacy').status_code == 200


def test_persona_page(client, db):
    html = html_of(client.get('/persona/Aelfwynn'))

    assert 'Lady Aelfwynn' in html
    assert '(she/her)' in html
    assert 'Modern name:  Anna Smith' in html
    assert 'Region: <b> Nordmark </b>' in html
    assert 'Also known as: Old Name' in html
    assert 'Alternative title(s): Baroness' in html
    assert 'Coronation' in html  # from the list of awards
    assert '/static/images/arms/bear.png' in html
    assert 'action="/recommend"' in html
    assert 'value="70"' in html


@pytest.mark.parametrize('path', ['/persona/Old%20Name', '/persona/aelfwynn', '/persona/%C3%86lfwynn'])
def test_persona_page_by_another_name_or_spelling(client, db, path):
    # Another persona of the same person shows the official one; names
    # compare without regard to case or accents (Æ as ae).
    html = html_of(client.get(path))

    assert '<title>Aelfwynn</title>' in html
    assert 'Also known as: Old Name' in html


def test_persona_page_hides_what_was_not_agreed_to(client, db):
    html = html_of(client.get('/persona/Aelfric'))

    assert 'they/them' not in html
    assert 'Smithson' not in html
    assert 'Modern name:' in html and 'on file' in html


def test_unknown_persona_is_an_error(client, db):
    assert client.get('/persona/Nobody').status_code == 500


def test_person_page(client, db):
    html = html_of(client.get('/person/Smith/Anna'))

    assert 'Award of Arms' in html and 'Coronation' in html
    assert 'Duchy' not in html


def test_awards_lists_award_types_by_group(client, db):
    html = html_of(client.get('/awards'))

    assert html.index('Duchy') < html.index('Drachenwald awards') < html.index('Award of Arms') < html.index('Order of the Panache')
    assert len(db.statements) == 1


def test_awards_post_without_choice_asks_for_one(client, db):
    response = client.post('/awards', data={})

    assert 'Please choose at least one award type.' in response.get_data(as_text=True)


def test_awards_post_lists_awards_of_chosen_types(client, db):
    html = html_of(client.post('/awards', data={'1': 'on', 'junk': 'on'}))

    results = html[html.index('<tbody'):]
    assert 'Aelfwynn' in results and 'Aelfric' in results
    assert 'Duke Bjorn' not in results


def test_awards_are_listed_under_the_official_name(client, db):
    db.add(Persona(id=72, name='Newest Name', person_id=7, official=0))
    db.execute('UPDATE personae SET official = 0 WHERE id = 70')
    db.execute('UPDATE personae SET official = 1 WHERE id = 72')

    html = html_of(client.get('/award?award=arms'))

    assert 'Newest Name' in html and 'href="/persona/Aelfwynn"' not in html


def test_date(client, db):
    html = html_of(client.get('/date?begin=2020-01-01&end=2020-12-31'))

    assert 'href="/persona/Aelfwynn"' in html
    assert 'Aelfric' not in html  # 2001


@pytest.mark.parametrize('begin, end', [('2020-5-1', '2020-5-1'), ('2020/05/01', '20200501')])
def test_date_reads_dates_as_people_type_them(client, db, begin, end):
    html = html_of(client.get('/date?begin=%s&end=%s' % (begin, end)))

    assert 'href="/persona/Aelfwynn"' in html


@pytest.mark.parametrize('begin, end, found, not_found', [
    ('', '2000-12-31', ['Duke Bjorn'], ['Aelfric', 'Aelfwynn']),
    ('2001-01-01', '', ['Aelfric', 'Aelfwynn'], ['Duke Bjorn']),
])
def test_date_with_an_open_end(client, db, begin, end, found, not_found):
    html = html_of(client.get('/date?begin=%s&end=%s' % (begin, end)))

    assert all('href="/persona/%s"' % name.replace(' ', '%20') in html for name in found)
    assert not any('href="/persona/%s"' % name.replace(' ', '%20') in html for name in not_found)


@pytest.mark.parametrize('begin, end', [('2020-02-30', '2020-12-31'), ('2020-01-01', 'soon'), ('soon', 'later')])
def test_date_without_valid_dates_finds_nothing(client, db, begin, end):
    html = html_of(client.get('/date?begin=%s&end=%s' % (begin, end)))

    assert 'href="/persona/' not in html
    assert db.statements == []  # nothing to ask the database


def test_date_leaves_out_awards_without_a_valid_date(client, db):
    db.add(Award(id=9, type_id=14, persona_id=80, event_id=1, date='2020-05-32'))

    for query in ('begin=2020-01-01&end=2020-12-31', 'begin=&end=2020-12-31', 'begin=2020-01-01&end='):
        assert 'Order of the Panache' not in html_of(client.get('/date?' + query))


def test_award_matches_part_of_the_name_in_any_case(client, db):
    html = html_of(client.get('/award?award=ARMS'))

    assert 'Aelfwynn' in html and 'Aelfric' in html
    assert 'Duke Bjorn' not in html


def test_crown(client, db):
    html = html_of(client.get('/crown?crown_id=4'))

    assert 'Erik &amp; Ingrid' in html
    assert 'Aelfwynn' in html and 'Duke Bjorn' not in html


def test_op_groups_by_precedence(client, db):
    html = html_of(client.post('/op', data={'precedence': '100'}))

    assert (html.index('<h3>Duchy</h3>') < html.index('Duke Bjorn')
            < html.index('<h3>Award of Arms</h3>') < html.index('href="/persona/Aelfwynn"'))
    assert 'href="/persona/Duke%20Bjorn"' in html


def test_op_lists_each_person_once_under_their_highest_award(client, db):
    # A Panache (300) for Old Name: Aelfwynn moves up, under her official name.
    db.add(Award(id=4, type_id=14, persona_id=71, crown_id=4, event_id=1, date='2021-01-01'))

    html = html_of(client.post('/op', data={'precedence': '100'}))

    assert html.count('href="/persona/Aelfwynn"') == 1
    assert html.index('<h3>Award of Arms awards</h3>') < html.index('href="/persona/Aelfwynn"') < html.index('<h3>Award of Arms</h3>')


def test_reigns(client, db):
    html = html_of(client.get('/reigns'))

    assert html.index('Erik and Ingrid') < html.index('Bjorn and Anna')
    assert 'From 1990-01-01 to 1990-06-01' in html


def test_armorial(client, db):
    html = html_of(client.get('/armorial'))

    assert 'href="/persona/Aelfwynn"' in html
    assert 'bear.png' in html
    assert 'Aelfric' not in html


def test_search_form(client, db):
    html = html_of(client.get('/search'))

    assert html.index('Bjorn &amp; Anna') < html.index('Erik &amp; Ingrid')
    assert '01 May 2020' in html


@pytest.mark.parametrize('name', ['aelfw', 'Old', 'AELFWYNN'])
def test_search_persona_single_match_redirects(client, db, name):
    response = client.post('/search', data={'persona': name})

    assert response.status_code == 302
    assert response.headers['Location'] == '/persona/Aelfwynn'


def test_search_persona_many_matches_lists_them(client, db):
    html = html_of(client.post('/search', data={'persona': 'aelf'}))

    assert 'Aelfwynn' in html and 'Aelfric' in html
    assert 'Old Name' in html  # as Aelfwynn's other name


def test_search_modern_name_single_match_redirects(client, db):
    response = client.post('/search', data={'surname': 'smi', 'forename': 'anna'})

    assert response.headers['Location'] == '/person/Smith/Anna'


@pytest.mark.parametrize('form', [{'surname': 'smi'}, {'forename': 'ANN'}])
def test_search_modern_name_by_one_field(client, db, form):
    html = html_of(client.post('/search', data=form))

    assert 'Anna Smith' in html and 'Anne Smithson' in html


def test_search_modern_name_leaves_out_people_who_did_not_agree(client, db):
    db.add(Person(id=10, surname='Smithy', forename='Hidden', region_id=1, consent="don't show"))

    html = html_of(client.post('/search', data={'surname': 'smi'}))

    assert 'Smithy' not in html


def test_search_by_date_redirects(client, db):
    response = client.post('/search', data={'begin': '2020-01-01', 'end': '2020-12-31'})

    assert response.headers['Location'] == '/date?begin=2020-01-01&end=2020-12-31'


def test_search_by_crown_and_award_redirect(client, db):
    assert client.post('/search', data={'crown': '4'}).headers['Location'] == '/crown?crown_id=4'
    assert client.post('/search', data={'award': 'Arms'}).headers['Location'] == '/award?award=Arms'


def test_search_with_two_kinds_of_search_shows_error(client, db):
    response = client.post('/search', data={'persona': 'aelf', 'award': 'Arms'})

    assert response.status_code == 200
    assert 'Choose a single type of search.' in response.get_data(as_text=True)


@pytest.mark.parametrize('form', [{'surname': 'ASTROM'}, {'forename': 'orjan'}, {'persona': 'IONE'}])
def test_search_ignores_case_and_accents(client, db, form):
    db.add(Person(id=11, surname='Åström', forename='Örjan', region_id=1, consent='same page'))
    db.add(Persona(id=110, name='Íone', person_id=11, official=1))

    response = client.post('/search', data=form)

    assert response.status_code == 302
    assert response.headers['Location'] in ('/person/%C3%85str%C3%B6m/%C3%96rjan', '/persona/%C3%8Done')


def add_person_without_official_persona(db):
    # As in the dev data: James is a persona, but not the official one.
    db.add(Person(id=12, region_id=1))
    db.add(Persona(id=120, name='James', person_id=12, official=0, search_name='James'))


def test_search_finds_a_persona_without_an_official_one(client, db):
    add_person_without_official_persona(db)

    response = client.post('/search', data={'persona': 'jam'})

    assert response.status_code == 302
    assert response.headers['Location'] == '/persona/James'


def test_search_lists_a_persona_without_an_official_one_among_others(client, db):
    add_person_without_official_persona(db)

    html = html_of(client.post('/search', data={'persona': 'e'}))

    assert html.index('Aelfwynn') < html.index('James')
    assert 'href="/persona/James"' in html


def test_persona_page_without_an_official_persona(client, db):
    add_person_without_official_persona(db)

    html = html_of(client.get('/persona/James'))

    assert '<title>James</title>' in html
    assert 'value="120"' in html
