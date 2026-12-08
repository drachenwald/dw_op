"""JSON table API and the Posthorn/Signet editors.

BROKEN: this code was written for SQLite (sqlite3.Row, sqlite_master,
:name parameters) and does not work on MySQL. The table name also comes
from the URL without being checked. It is moved here unchanged; fix or
remove it in a separate change.
"""

import json
import sqlite3

from flask import Blueprint, render_template, request, Response

from dw_op.auth import login_required
from dw_op.db import get_db

bp = Blueprint('editor', __name__)


#
# JSON API
#

class SQLite3RowEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, sqlite3.Row):
            return dict(obj)
        return super().default(self, obj)


def api_read_table(c, table):
    query = 'SELECT * FROM {}'.format(table)
    c.execute(query)

    return json.dumps(
        {r['id']: r for r in c.fetchall()}, cls=SQLite3RowEncoder
    )


def api_create_row(c, table, data):
    if 'id' in data:
        raise ValueError

    query = 'INSERT INTO {} ({}) VALUES ({})'.format(
        table,
        ', '.join(data),
        ', '.join(':{}'.format(k) for k in data)
    )

    c.execute(query, data)
    return json.dumps({'id': c.lastrowid})


def api_read_row(c, table, id):
    query = 'SELECT * FROM {} WHERE id = %s'.format(table)
    c.execute(query, (id,))
    return json.dumps(c.fetchone(), cls=SQLite3RowEncoder)


def api_update_row(c, table, id, data):
    if 'id' in data:
        raise ValueError
    data['id'] = id

    query = 'UPDATE {} SET {} WHERE id = :id'.format(
        table,
        ', '.join('{} = :{}'.format(k, k) for k in data)
    )

    c.execute(query, data)


def api_delete_row(c, table, id):
    query = 'DELETE FROM {} WHERE id = %s'.format(table)
    c.execute(query, (id,))


def api_list_tables(c):
    query = 'SELECT name FROM sqlite_master WHERE type = "table"'
    c.execute(query)
    return json.dumps([t[0] for t in c.fetchall()])


@bp.route('/api/tables', methods=['GET'])
@login_required
def api_tables():
    db = get_db()
    c = db.cursor()
    return Response(api_list_tables(c), mimetype='application/json')


@bp.route('/api/<table>', methods=['GET', 'POST'])
@login_required
def api_table(table):
    db = get_db()
    c = db.cursor()

    if request.method == 'GET':
        # retrieve a table
        return Response(api_read_table(c, table), mimetype='application/json')
    elif request.method == 'POST':
        # create a row
        with db:
            return Response(
                api_create_row(c, table, request.get_json()),
                mimetype='application/json'
            )
    else:
        # should not happen
        raise ValueError


@bp.route('/api/<table>/<int:id>', methods=['GET', 'PATCH', 'DELETE'])
@login_required
def api_table_id(table, id):
    db = get_db()
    c = db.cursor()

    if request.method == 'GET':
        # retrieve a row
        return Response(api_read_row(c, table, id), mimetype='application/json')
    elif request.method == 'PATCH':
        # update a row
        with db:
            api_update_row(c, table, id, request.get_json())
            return Response(status=200)
    elif request.method == 'DELETE':
        # delete a row
        with db:
            api_delete_row(c, table, id)
            return Response(status=200)
    else:
        # should not happen
        raise ValueError


@bp.route('/posthorn/editor')
@login_required
def show_posthorn_editor():
    tables = json.loads(api_list_tables(get_db().cursor()))

    return render_template(
        'editor.html',
        tables=tables,
        model_type='PosthornModel'
    )


@bp.route('/signet/editor')
@login_required
def show_signet_editor():
#    tables = json.loads(api_list_tables(get_db().cursor()))
    tables = ['awards', 'scribes', 'scroll_status']

    return render_template(
        'editor.html',
        tables=tables,
        model_type='SignetModel'
    )
