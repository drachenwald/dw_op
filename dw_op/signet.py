"""Signet (scroll) pages, behind login."""

from flask import Blueprint, render_template

from dw_op.auth import login_required
from dw_op import db

bp = Blueprint('signet', __name__)


@bp.route('/signet/backlog', methods=['GET', 'POST'])
@login_required
def backlog():
    results = db.query('SELECT personae.name AS persona, award_types.name AS award, crowns.name AS crown, awards.date AS date, events.name AS event, scroll_status.name AS status, scribes.name AS scribe FROM awards JOIN personae ON awards.persona_id = personae.id JOIN award_types ON awards.type_id = award_types.id JOIN events ON awards.event_id = events.id LEFT OUTER JOIN crowns ON awards.crown_id = crowns.id JOIN scroll_status ON awards.scroll_status_id = scroll_status.id JOIN scribes ON awards.scribe_id = scribes.id WHERE awards.scroll_status_id != 4 ORDER BY awards.date, personae.name')

    return render_template(
        'backlog.html',
        results=results
    )
