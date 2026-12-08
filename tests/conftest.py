import pytest

from dw_op import create_app


@pytest.fixture
def app():
    return create_app({
        'TESTING': True,
        'SECRET_KEY': 'test',
        'DB_HOST': 'no-database-in-unit-tests.invalid',
    })


@pytest.fixture
def client(app):
    return app.test_client()
