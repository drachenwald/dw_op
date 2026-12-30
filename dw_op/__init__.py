"""The Drachenwald Order of Precedence web app.

create_app() builds the Flask app. viewer.py calls it, so gunicorn's
viewer:app and `flask --app viewer` keep working.
"""

import os
import re
import traceback

from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix

# Repo root. templates/, static/ and config.py live here for now.
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def default_config():
    return dict(
        SECRET_KEY=os.urandom(128),
        DEBUG=False
    )


def create_app(test_config=None):
    """Build the app.

    Config is read in this order, later values winning: default_config(),
    the file named by the DW_OP_CONFIG env var (default: config.py in the repo
    root, which dw-docker mounts at /app/config.py), then test_config.
    """
    app = Flask(
        __name__,
        template_folder=os.path.join(ROOT_DIR, 'templates'),
        static_folder=os.path.join(ROOT_DIR, 'static'),
    )
    # Behind the dw-docker nginx proxy: trust its X-Forwarded-Proto, so url_for and
    # request.url use https.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)

    app.config.update(default_config())
    app.config.from_pyfile(os.environ.get('DW_OP_CONFIG', os.path.join(ROOT_DIR, 'config.py')))
    if test_config is not None:
        app.config.update(test_config)

    from dw_op.auth import User
    app.config['USERS'] = { x[0]: User(*x) for x in app.config.get('USERS', ()) }

    from dw_op import auth, db, editor, health, public, recommend, signet
    db.init_app(app)
    app.register_blueprint(public.bp)
    app.register_blueprint(recommend.bp)
    app.register_blueprint(signet.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(editor.bp)
    app.register_blueprint(health.bp)

    app.register_error_handler(Exception, handle_exception)
    app.add_template_filter(paragraphize, 'paragraphize')

    return app


def handle_exception(ex):
  ex_text = traceback.format_exc()
  return render_template('exception.html', ex=ex_text), 500


def paragraphize(text):
    text = '\n'.join(l.strip() for l in text.splitlines())
    paras = re.split(r'\n{2,}', text)
    return '\n\n'.join('<p>{}</p>'.format(p) for p in paras)
