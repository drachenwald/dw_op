"""Signet (scroll) pages, behind login."""

from flask import Blueprint, render_template
from sqlalchemy import select

from dw_op import db
from dw_op.auth import login_required
from dw_op.models import Award, AwardType, Crown, Event, Persona, Scribe, ScrollStatus

bp = Blueprint('signet', __name__)


@bp.route('/signet/backlog', methods=['GET', 'POST'])
@login_required
def backlog():
    results = db.query(
        select(Persona.name.label('persona'), AwardType.name.label('award'), Crown.name.label('crown'),
               Award.date.label('date'), Event.name.label('event'), ScrollStatus.name.label('status'),
               Scribe.name.label('scribe'))
        .select_from(Award)
        .join(Award.persona)
        .join(Award.type)
        .join(Award.event)
        .outerjoin(Award.crown)
        .join(ScrollStatus, Award.scroll_status_id == ScrollStatus.id)
        .join(Scribe, Award.scribe_id == Scribe.id)
        .where(Award.scroll_status_id != 4)
        .order_by(Award.date, Persona.name))

    return render_template(
        'backlog.html',
        results=results
    )
