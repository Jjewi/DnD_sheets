from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)

    characters = relationship("Character", back_populates="owner", cascade="all, delete-orphan")


class Character(Base):
    __tablename__ = "characters"
    __table_args__ = (Index("ix_characters_owner_id_id", "owner_id", "id"),)

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    version = Column(Integer, nullable=False, server_default="1")
    name = Column(String, index=True, nullable=False)
    race = Column(String)
    class_name = Column(String)
    experience = Column(Integer, default=0)
    hp = Column(Integer, default=0)

    # Характеристики
    strength_score = Column(Integer, default=10)
    dexterity_score = Column(Integer, default=10)
    constitution_score = Column(Integer, default=10)
    intelligence_score = Column(Integer, default=10)
    wisdom_score = Column(Integer, default=10)
    charisma_score = Column(Integer, default=10)

    # Боевые параметры
    armour_class = Column(Integer, default=10)
    speed = Column(Integer, default=30)
    initiative = Column(Integer, default=0)
    inspiration = Column(Boolean, default=False)

    # всё остальное(слабости привязанности сильные слабые стороны мировоззрение языки инвентарь особоые умения
    details = Column(JSON, default=dict)
    calculation = Column(JSON, nullable=True)

    # Связь
    owner = relationship("User", back_populates="characters")


class Race(Base):
    """Searchable head of a private article. Its history lives in RaceRevision."""

    __tablename__ = "races"
    __table_args__ = (
        Index(
            "ix_races_search",
            "search_name",
            postgresql_using="gin",
            postgresql_ops={"search_name": "gin_trgm_ops"},
        ),
    )

    id = Column(Integer, primary_key=True)
    owner_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    search_name = Column(String, nullable=False)
    source = Column(String, nullable=False)
    edition = Column(String, nullable=False)


class RaceRevision(Base):
    __tablename__ = "race_revisions"

    race_id = Column(Integer, ForeignKey("races.id", ondelete="CASCADE"), primary_key=True)
    version = Column(Integer, primary_key=True)
    article = Column(JSON, nullable=False)
