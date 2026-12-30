"""The engine's settings come from the config, with defaults."""

import pytest
import sqlalchemy.exc
from sqlalchemy import create_engine, text

from dw_op import collation, db
from dw_op.models import Base

CONFIG = {'DB_USER': 'op', 'DB_PWD': 'op', 'DB_HOST': 'db', 'DB_DATABASE': 'drachdb'}


def settings_of(engine):
    pool = engine.pool
    return {
        'DB_POOL_SIZE': pool.size(),
        'DB_MAX_OVERFLOW': pool._max_overflow,
        'DB_POOL_TIMEOUT': pool._timeout,
        'DB_POOL_RECYCLE': pool._recycle,
        'DB_ECHO': bool(engine.echo),
    }


def test_defaults_when_the_config_sets_nothing():
    # As with the production config.py, which has none of these keys.
    engine = db.create_db_engine(CONFIG)

    assert settings_of(engine) == db.ENGINE_DEFAULTS
    assert engine.pool._pre_ping


def test_config_overrides_the_defaults():
    chosen = {'DB_POOL_SIZE': 2, 'DB_MAX_OVERFLOW': 0, 'DB_POOL_TIMEOUT': 5, 'DB_POOL_RECYCLE': 600, 'DB_ECHO': True}

    engine = db.create_db_engine(dict(CONFIG, **chosen))

    assert settings_of(engine) == chosen


@pytest.mark.parametrize('env, key, value', [
    ({}, 'DB_ECHO', False),
    ({'DW_OP_DB_ECHO': '1'}, 'DB_ECHO', True),
    ({'DW_OP_DB_POOL_SIZE': '3'}, 'DB_POOL_SIZE', 3),
    ({'DW_OP_DB_POOL_RECYCLE': '900'}, 'DB_POOL_RECYCLE', 900),
])
def test_repo_config_reads_env_vars(monkeypatch, env, key, value):
    from dw_op import create_app
    for name in ('DW_OP_DB_ECHO', 'DW_OP_DB_POOL_SIZE', 'DW_OP_DB_MAX_OVERFLOW',
                 'DW_OP_DB_POOL_TIMEOUT', 'DW_OP_DB_POOL_RECYCLE'):
        monkeypatch.delenv(name, raising=False)
    for name, v in env.items():
        monkeypatch.setenv(name, v)
    monkeypatch.delenv('DW_OP_CONFIG', raising=False)

    app = create_app()

    assert app.config.get(key, db.ENGINE_DEFAULTS[key]) == value
    assert settings_of(db.create_db_engine(app.config))[key] == value


def test_db_url_runs_on_another_database_read_only(tmp_path):
    url = 'sqlite:///%s' % (tmp_path / 'op.sqlite')
    Base.metadata.create_all(collation.install(create_engine(url)))
    engine = db.create_db_engine(dict(CONFIG, DB_URL=url))

    with engine.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM personae')).scalar() == 0
        with pytest.raises(sqlalchemy.exc.OperationalError, match='readonly'):
            conn.execute(text("INSERT INTO regions (id, name) VALUES (1, 'x')"))


def test_connect_db_raises_database_unavailable_with_the_cause(tmp_path):
    from dw_op import create_app
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'DB_URL': 'sqlite:///%s' % (tmp_path / 'missing' / 'op.sqlite')})

    with app.app_context():
        with pytest.raises(db.DatabaseUnavailable, match='^Could not connect to the database$') as error:
            db.connect_db()
    assert isinstance(error.value.__cause__, sqlalchemy.exc.OperationalError)


def test_pages_without_a_database(tmp_path):
    from dw_op import create_app
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'DB_URL': 'sqlite:///%s' % (tmp_path / 'missing' / 'op.sqlite')})
    client = app.test_client()

    page = client.get('/')
    assert page.status_code == 500
    assert 'DatabaseUnavailable: Could not connect to the database' in page.get_data(as_text=True)
    assert 'exceptions must derive from BaseException' not in page.get_data(as_text=True)
    assert client.get('/healthz').status_code == 503
