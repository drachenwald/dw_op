"""/healthz: whether the app is up and can reach its database.

For Docker's HEALTHCHECK and uptime monitors. It answers 200 "ok" or
503 "unavailable" as plain text, and never says why.
"""

from flask import Blueprint, Response

from dw_op import db

bp = Blueprint('health', __name__)


@bp.route('/healthz')
def healthz():
    try:
        db.query_value('SELECT 1')
    except Exception:
        return _plain('unavailable', 503)
    return _plain('ok', 200)


def _plain(text, status):
    response = Response(text + '\n', status=status, mimetype='text/plain')
    response.headers['Cache-Control'] = 'no-store'
    return response
