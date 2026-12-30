"""The database tables as SQLAlchemy ORM classes.

They describe the existing schema (sql-init/), and do not change it.
Some links the code relies on have no foreign key in the database, such
as award_types.group_id and personae.person_id; the ForeignKey here only
tells SQLAlchemy how the tables join.

Dates of awards and reigns are text (YYYY-MM-DD) in the database, and
stay text here. Text compares without regard to case or accents, as
MariaDB's collation does; see collation.py.
"""

import datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from dw_op.collation import names_text

LISTED = ('same page', 'seperate pages')  # consent to show the modern name
CONSENT = LISTED + ("don't show",)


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
    accept_recommendations: Mapped[bool] = mapped_column(Boolean)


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
    category_id: Mapped[int | None] = mapped_column(ForeignKey('award_categories.id'))
    tooltip: Mapped[str | None] = mapped_column(names_text(128))
    default_title: Mapped[str | None] = mapped_column(names_text(64))

    group: Mapped[Group] = relationship()
    category: Mapped[AwardCategory | None] = relationship()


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
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    surname: Mapped[str | None] = mapped_column(names_text())
    forename: Mapped[str | None] = mapped_column(names_text())
    region_id: Mapped[int] = mapped_column(ForeignKey('regions.id'))
    last_name: Mapped[str | None] = mapped_column(names_text())
    first_name: Mapped[str | None] = mapped_column(names_text())
    blazon: Mapped[str | None] = mapped_column(names_text())
    emblazon: Mapped[str | None] = mapped_column(names_text())
    notes: Mapped[str | None] = mapped_column(names_text())
    consent: Mapped[str] = mapped_column(
        Enum(*CONSENT, name='consent', create_constraint=False), default="don't show")

    region: Mapped[Region] = relationship()
    personae: Mapped[list['Persona']] = relationship(back_populates='person', order_by='Persona.id')


class Persona(Base):
    """A name someone is known by. One persona per person is official."""
    __tablename__ = 'personae'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(names_text())
    pronouns: Mapped[str | None] = mapped_column(names_text(32))
    display_pronouns: Mapped[bool] = mapped_column(Boolean, default=False)
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id'))
    official: Mapped[int] = mapped_column(Integer)
    search_name: Mapped[str | None] = mapped_column(names_text())

    person: Mapped[Person] = relationship(back_populates='personae')
    titles: Mapped[list['Title']] = relationship(order_by='Title.id')


class Title(Base):
    __tablename__ = 'titles'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    persona_id: Mapped[int] = mapped_column(ForeignKey('personae.id'))
    title: Mapped[str] = mapped_column(names_text(64))
    main: Mapped[bool | None] = mapped_column(Boolean)
    display_title: Mapped[bool] = mapped_column(Boolean, default=False)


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
    date: Mapped[str | None] = mapped_column(names_text())
    scribe_id: Mapped[int | None] = mapped_column(ForeignKey('scribes.id'))
    scroll_status_id: Mapped[int | None] = mapped_column(ForeignKey('scroll_status.id'))
    scroll_updated: Mapped[str | None] = mapped_column(names_text())
    scroll_comment: Mapped[str | None] = mapped_column(names_text())
    provenance: Mapped[str | None] = mapped_column(names_text())
    last_updated: Mapped[datetime.datetime | None] = mapped_column(DateTime, server_default=func.now())

    type: Mapped[AwardType] = relationship()
    persona: Mapped[Persona] = relationship()
    crown: Mapped[Crown | None] = relationship()
    event: Mapped[Event | None] = relationship()


class Reign(Base):
    __tablename__ = 'reigns'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    sov1: Mapped[str | None] = mapped_column(names_text())
    sov2: Mapped[str | None] = mapped_column(names_text())
    begin: Mapped[str | None] = mapped_column(names_text())
    end: Mapped[str | None] = mapped_column(names_text())

    @property
    def sovereigns(self):
        # As CONCAT() did: no names when one is missing.
        if self.sov1 is None or self.sov2 is None:
            return None
        return '%s and %s' % (self.sov1, self.sov2)
