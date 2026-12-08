
from sqlalchemy import (
    Column, Integer, String, Boolean, ForeignKey
)

from database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(String(1000), default="")


class Diagram(Base):
    __tablename__ = "diagrams"

    id = Column(Integer, primary_key=True)
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False
    )
    name = Column(String(255), nullable=False)


class Entity(Base):
    __tablename__ = "entities"

    id = Column(Integer, primary_key=True)
    diagram_id = Column(
        Integer,
        ForeignKey("diagrams.id", ondelete="CASCADE"),
        nullable=False
    )
    name = Column(String(255), nullable=False)
    x = Column(Integer, default=0)
    y = Column(Integer, default=0)


class Attribute(Base):
    __tablename__ = "attributes"

    id = Column(Integer, primary_key=True)
    entity_id = Column(
        Integer,
        ForeignKey("entities.id", ondelete="CASCADE"),
        nullable=False
    )
    name = Column(String(255), nullable=False)
    data_type = Column(String(100), nullable=False)
    is_primary_key = Column(Boolean, default=False)
    is_foreign_key = Column(Boolean, default=False)
    is_nullable = Column(Boolean, default=True)


class Relationship(Base):
    __tablename__ = "relationships"

    id = Column(Integer, primary_key=True)
    diagram_id = Column(
        Integer,
        ForeignKey("diagrams.id", ondelete="CASCADE"),
        nullable=False
    )
    source_entity_id = Column(
        Integer,
        ForeignKey("entities.id", ondelete="CASCADE"),
        nullable=False
    )
    target_entity_id = Column(
        Integer,
        ForeignKey("entities.id", ondelete="CASCADE"),
        nullable=False
    )
    cardinality = Column(String(10), default="1:N")
