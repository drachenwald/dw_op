"""The app's own connections are read-only.

These tests use the app's real engine, not the test's transaction. The
writes they try match no rows, so they would change nothing even if the
connection were not read-only.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from dw_op import create_app
from dw_op import db as dw_db

WRITE = 'UPDATE scribes SET name = name WHERE id = -1'
READ_ONLY_ERROR = 1792  # Cannot execute statement in a READ ONLY transaction


@pytest.fixture
def real_app(db_config):
    app = create_app(dict(db_config, TESTING=True, SECRET_KEY='test'))
    yield app
    with app.app_context():
        dw_db.get_engine().dispose()


def assert_refused(error):
    assert error.value.orig.errno == READ_ONLY_ERROR


def test_pages_still_read(real_app):
    response = real_app.test_client().get('/')

    assert response.status_code == 200


def test_query_refuses_to_write(real_app):
    with real_app.app_context():
        with pytest.raises(DBAPIError) as error:
            dw_db.query(WRITE)
    assert_refused(error)


def test_cursor_refuses_to_write(real_app):
    with real_app.app_context():
        cursor = dw_db.get_db().cursor()
        with pytest.raises(Exception) as error:
            cursor.execute(WRITE)
    assert error.value.errno == READ_ONLY_ERROR


def test_replacement_connections_are_read_only_too(real_app):
    with real_app.app_context():
        engine = dw_db.get_engine()
        with engine.connect() as conn:
            conn.invalidate()  # as when the server has closed it
        with engine.connect() as conn:
            with pytest.raises(DBAPIError) as error:
                conn.execute(text(WRITE))
    assert_refused(error)


def test_healthz_ok_with_the_real_engine(real_app):
    assert real_app.test_client().get('/healthz').status_code == 200


def test_healthz_unavailable_when_the_database_cannot_be_reached(db_config):
    app = create_app(dict(db_config, DB_PORT=1, TESTING=True, SECRET_KEY='test'))

    response = app.test_client().get('/healthz')

    assert response.status_code == 503
    assert response.get_data(as_text=True) == 'unavailable\n'
