"""MySQL/MariaDB connection, one per app context."""

import mysql.connector
from flask import current_app, g


def connect_db():
    try:
        mysqluser = current_app.config['DB_USER']
        mysqlpwd = current_app.config['DB_PWD']
        mysqldb = current_app.config['DB_DATABASE']
        dbhost = current_app.config['DB_HOST']

        db = mysql.connector.connect(user=mysqluser, password=mysqlpwd, host=dbhost, database=mysqldb, autocommit=True)

        return db
    except Exception as e:
        raise ("error: %s - %s - %s" % (dbhost, mysqldb, e))

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = connect_db()
    return db


def close_db(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def do_query(cursor, query, *params):
    cursor.execute(query, params)
    return [tuple(r) for r in cursor.fetchall()]

def do_query_value(cursor, query, *params):
    return do_query(cursor, query, *params)[0][0]


def init_app(app):
    app.teardown_appcontext(close_db)
