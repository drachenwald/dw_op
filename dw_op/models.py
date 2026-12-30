"""The database tables as SQLAlchemy ORM classes.

They describe the existing schema (sql-init/), and do not change it.
Some links the code relies on have no foreign key in the database, such
as award_types.group_id and personae.person_id; the ForeignKey here only
tells SQLAlchemy how the tables join.

Dates of awards and reigns are text (YYYY-MM-DD) in the database. They
come back as StoredDate: the text as stored, with .date for the date
itself (see DateText). Text compares without regard to case or accents,
as MariaDB's collation does; see collation.py.
"""

import datetime
import re

from sqlalchemy import TIMESTAMP, Boolean, Date, Enum, ForeignKey, Integer, Text, TypeDecorator, and_, func, or_, text
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from dw_op.collation import names_text

LISTED = ('same page', 'seperate pages')  # consent to show the modern name
CONSENT = LISTED + ("don't show",)

ISO_DATE = re.compile(r'\d{4}-\d{2}-\d{2}')
# What people type: 2020-05-01, 2020-5-1, 2020/05/01, 2020.5.1 or 20200501.
TYPED_DATE = re.compile(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})|(\d{4})(\d{2})(\d{2})')


def parse_date(text):
    """The date in text as stored (YYYY-MM-DD), or None if it is not a valid one."""
    if isinstance(text, datetime.date):
        return text
    if text is None or not ISO_DATE.fullmatch(text):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def parse_typed_date(text):
    """A date as someone typed it (see TYPED_DATE), or None if it is not one.

    MariaDB's date() reads these too; SQLite's does not, so the app reads
    them itself, the same on every database.
    """
    match = TYPED_DATE.fullmatch((text or '').strip())
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups() if part is not None)
    try:
        return datetime.date(year, month, day)
    except ValueError:
        return None


class StoredDate(str):
    """A date column's text, as stored, and so as the pages show it.

    .date is the date, or None when the text is not a valid date (see
    check_data). It stays text so that pages show, compare and sort it
    as before, also when it is not valid.
    """

    @property
    def date(self):
        return parse_date(str(self))


class DateText(TypeDecorator):
    """A date kept as YYYY-MM-DD text: reads as StoredDate, and takes a date or text."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.isoformat() if isinstance(value, datetime.date) else value

    def process_result_value(self, value, dialect):
        return None if value is None else StoredDate(value)


class Base(DeclarativeBase):
    pass


class Region(Base):
    __tablename__ = 'regions'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(names_text())


class Group(Base):
    """A kingdom, principality or barony: a branch that gives awards."""
    __tablename__ = 'groups'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())
    accept_recommendations: Mapped[bool] = mapped_column(
        Boolean, comment='Should this group show up in the recommendation form?')


class AwardCategory(Base):
    __tablename__ = 'award_categories'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(names_text())


class AwardType(Base):
    __tablename__ = 'award_types'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())
    precedence: Mapped[int] = mapped_column(Integer)
    group_id: Mapped[int] = mapped_column(ForeignKey('groups.id'))
    open: Mapped[int | None] = mapped_column(Integer)
    repeatable: Mapped[bool | None] = mapped_column(Boolean)
    recommendable: Mapped[bool | None] = mapped_column(Boolean)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey('award_categories.id'), comment='category for the awart type.  Influences the recommendation form')
    tooltip: Mapped[str | None] = mapped_column(names_text(128))
    default_title: Mapped[str | None] = mapped_column(names_text(64))

    group: Mapped[Group] = relationship()
    category: Mapped[AwardCategory | None] = relationship()

    @hybrid_property
    def can_be_recommended(self):
        """Open (or not closed) and marked recommendable."""
        return self.open in (1, None) and bool(self.recommendable)

    @can_be_recommended.inplace.expression
    @classmethod
    def _can_be_recommended(cls):
        return and_(or_(cls.open == 1, cls.open.is_(None)), cls.recommendable == True)  # noqa: E712


class Crown(Base):
    """A royal couple (or one sovereign) who gave awards."""
    __tablename__ = 'crowns'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(names_text())


class Event(Base):
    __tablename__ = 'events'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    startdate: Mapped[datetime.date | None] = mapped_column(Date)
    name: Mapped[str] = mapped_column(names_text())
    slug: Mapped[str | None] = mapped_column(names_text(255))
    provenance: Mapped[str | None] = mapped_column(names_text())


class Person(Base):
    """A real person, who has one or more personae."""
    __tablename__ = 'people'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, server_default=text('0'))
    surname: Mapped[str | None] = mapped_column(names_text(), comment='2023-07-02: NULL until consent is given')
    forename: Mapped[str | None] = mapped_column(names_text(), comment='2023-07-02: NULL until consent is given')
    region_id: Mapped[int] = mapped_column(ForeignKey('regions.id'))
    last_name: Mapped[str | None] = mapped_column(names_text())
    first_name: Mapped[str | None] = mapped_column(names_text())
    blazon: Mapped[str | None] = mapped_column(names_text())
    emblazon: Mapped[str | None] = mapped_column(names_text())
    notes: Mapped[str | None] = mapped_column(names_text())
    consent: Mapped[str] = mapped_column(
        Enum(*CONSENT, name='consent', create_constraint=False), default="don't show",
        server_default=text("'don''t show'"))  # as SQL, so it reads the same as MariaDB reports it

    region: Mapped[Region] = relationship()
    personae: Mapped[list['Persona']] = relationship(back_populates='person', order_by='Persona.id')

    @hybrid_property
    def listed(self):
        """Agreed to be found by their modern name."""
        return self.consent in LISTED

    @listed.inplace.expression
    @classmethod
    def _listed(cls):
        return cls.consent.in_(LISTED)

    @property
    def official_persona(self):
        """The persona marked official, or None if there is none."""
        return next((p for p in self.personae if p.official == 1), None)

    @property
    def has_modern_name(self):
        return self.surname is not None or self.forename is not None

    @property
    def shows_modern_name(self):
        """Agreed to have the modern name on the persona page."""
        return self.consent == 'same page'

    @property
    def modern_name(self):
        """'Forename Surname', or None when a part is missing."""
        if self.forename is None or self.surname is None:
            return None
        return '%s %s' % (self.forename, self.surname)


class Persona(Base):
    """A name someone is known by. One persona per person is official."""
    __tablename__ = 'personae'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())
    pronouns: Mapped[str | None] = mapped_column(names_text(32), comment='Preferred pronouns')
    display_pronouns: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('0'))
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id'))
    official: Mapped[int] = mapped_column(Integer)
    search_name: Mapped[str | None] = mapped_column(names_text())

    person: Mapped[Person] = relationship(back_populates='personae')
    titles: Mapped[list['Title']] = relationship(order_by='Title.id')

    @hybrid_property
    def is_official(self):
        return self.official == 1

    @property
    def official_persona(self):
        """The person's official persona; without one, this persona."""
        return self.person.official_persona or self

    @property
    def other_names(self):
        """The person's other personae, newest first."""
        official = self.official_persona
        return [p.name for p in reversed(self.person.personae) if p is not official]

    @property
    def main_title(self):
        return next((t for t in self.titles if t.main), None)

    @property
    def shown_title(self):
        """The main title, if it is to be shown; else ''."""
        title = self.main_title
        return title.title if title is not None and title.display_title else ''

    @property
    def alternative_titles(self):
        """Titles to show besides the main one."""
        return [t.title for t in self.titles if not t.main and t.display_title]

    @property
    def shown_pronouns(self):
        """The pronouns, if they are to be shown; else ''."""
        return self.pronouns if self.display_pronouns else ''


class Title(Base):
    __tablename__ = 'titles'
    __table_args__ = {'comment': 'Table to hold preferred titles per persona'}
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    persona_id: Mapped[int] = mapped_column(ForeignKey('personae.id'), comment='Persona for the title')
    title: Mapped[str] = mapped_column(names_text(64))
    main: Mapped[bool | None] = mapped_column(Boolean)
    display_title: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('0'))


class Scribe(Base):
    __tablename__ = 'scribes'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())
    description: Mapped[str | None] = mapped_column(names_text())


class ScrollStatus(Base):
    __tablename__ = 'scroll_status'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())


class Award(Base):
    """One award given to one persona."""
    __tablename__ = 'awards'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_id: Mapped[int] = mapped_column(ForeignKey('award_types.id'))
    persona_id: Mapped[int] = mapped_column(ForeignKey('personae.id'))
    crown_id: Mapped[int | None] = mapped_column(ForeignKey('crowns.id'))
    event_id: Mapped[int | None] = mapped_column(ForeignKey('events.id'))
    date: Mapped[str | None] = mapped_column(DateText)
    scribe_id: Mapped[int | None] = mapped_column(ForeignKey('scribes.id'))
    scroll_status_id: Mapped[int | None] = mapped_column(ForeignKey('scroll_status.id'))
    scroll_updated: Mapped[str | None] = mapped_column(names_text())
    scroll_comment: Mapped[str | None] = mapped_column(names_text())
    provenance: Mapped[str | None] = mapped_column(names_text())
    last_updated: Mapped[datetime.datetime | None] = mapped_column(
        TIMESTAMP, nullable=True, server_default=func.current_timestamp())

    type: Mapped[AwardType] = relationship()
    persona: Mapped[Persona] = relationship()

    @property
    def given_on(self):
        """The date as a date, or None if it is not a valid one."""
        return parse_date(self.date)
    crown: Mapped[Crown | None] = relationship()
    event: Mapped[Event | None] = relationship()


class Reign(Base):
    __tablename__ = 'reigns'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    sov1: Mapped[str | None] = mapped_column(names_text())
    sov2: Mapped[str | None] = mapped_column(names_text())
    begin: Mapped[str | None] = mapped_column(DateText)
    end: Mapped[str | None] = mapped_column(DateText)

    @property
    def begins_on(self):
        return parse_date(self.begin)

    @property
    def ends_on(self):
        return parse_date(self.end)

    @property
    def ongoing(self):
        """No end yet: the current reign."""
        return self.end in (None, '')

    @property
    def sovereigns(self):
        # As CONCAT() did: no names when one is missing.
        if self.sov1 is None or self.sov2 is None:
            return None
        return '%s and %s' % (self.sov1, self.sov2)
