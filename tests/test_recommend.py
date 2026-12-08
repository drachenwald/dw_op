"""The first two steps of the recommend form. The last step calls Google
and is tested once that is behind a seam."""


def recommend_lists(db):
    db.on('FROM award_categories', [(1, 'Arts & Sciences'), (2, 'Service')])
    db.on('accept_recommendations = 1', [(2, 'Drachenwald'), (5, 'Nordmark')])


def test_start_page(client, db):
    recommend_lists(db)

    response = client.get('/recommend')

    assert response.status_code == 200
    assert 'Award Recommendation' in response.get_data(as_text=True)


def test_step_0_requires_a_persona(client, db):
    recommend_lists(db)

    response = client.post('/recommend', data={'state': '0', 'persona': ' ', 'origin': 'recommend'})

    assert response.status_code == 200
    assert 'You must specify a persona.' in response.get_data(as_text=True)


def test_step_0_searches_normalized_name(client, db):
    recommend_lists(db)
    db.on('p.search_name LIKE', [(70, 'Ælfwynn', 7, 'Old Name')])

    response = client.post('/recommend', data={'state': '0', 'persona': 'Ælfwynn', 'origin': 'recommend'})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'value="70"' in html
    assert '(also known as Old Name)' in html
    assert 'Service' in html and 'Nordmark' in html
    assert db.params_for('p.search_name LIKE') == [('%Aelfwynn%', '%Aelfwynn%')]


def test_step_1_known_persona_lists_awards_to_recommend(client, db):
    recommend_lists(db)
    db.on('SELECT name FROM personae WHERE id', [('Aelfwynn',)])
    db.on('WHERE p1.id = %s ORDER BY', [('Award of Arms', '2020-05-01', 200)])
    db.on('AS a ON award_types.id = a.id', [(14, 'Order of the Panache', 2, 500, 'For arts')])
    db.on('FROM groups WHERE id != 1', [(2, 'Drachenwald')])

    response = client.post('/recommend', data={'state': '1', 'persona': '70', 'type': ['1'], 'branch': ['2']})

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<h2>Aelfwynn</h2>' in html
    assert 'Order of the Panache' in html
    assert 'id="crown_2"' in html


def test_step_1_unknown_persona(client, db):
    recommend_lists(db)
    db.on('FROM groups WHERE id != 1', [(5, 'Nordmark')])

    response = client.post('/recommend', data={'state': '1', 'unknown': 'New Person', 'type': ['1'], 'branch': ['5']})

    assert response.status_code == 200
    assert '<h2>New Person</h2>' in response.get_data(as_text=True)


def test_step_0_from_persona_page_looks_up_by_id(client, db):
    # The button on a persona page sends the persona id and origin=persona.
    recommend_lists(db)
    db.on('WHERE p.id =%s', [(70, 'Aelfwynn', 7, None)])

    response = client.post('/recommend', data={'state': '0', 'persona': '70', 'origin': 'persona'})

    assert response.status_code == 200
    assert 'value="70"' in response.get_data(as_text=True)
    assert db.params_for('WHERE p.id =%s') == [('70',)]
