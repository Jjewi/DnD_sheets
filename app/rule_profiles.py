"""Immutable inputs to character creation. These are server-side references, not ACLs."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Id = Annotated[int, Field(strict=True, gt=0)]


class Snapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class EntryRef(Snapshot):
    edition: Key
    category: Key
    version: Id


class CatalogRef(EntryRef):
    """Only the official catalog can supply a book ID."""

    book: Key
    entry_id: Key


class LibraryRef(EntryRef):
    """Private material, even if the author's free-text source says 'PHB'."""

    owner_id: Id
    article_id: Id
    variant_id: UUID | None = None


class CategoryBooks(Snapshot):
    category: Key
    books: frozenset[Key] | None  # None opens the category, an empty set closes it.


class SourceLimits(Snapshot):
    books: frozenset[Key] | None = None
    categories: tuple[CategoryBooks, ...] = ()
    exceptions: frozenset[CatalogRef] = frozenset()

    @model_validator(mode="after")
    def unique_categories(self):
        if len({item.category for item in self.categories}) != len(self.categories):
            raise ValueError("Повтор категории в ограничениях источников")
        return self


class RuleProfile(Snapshot):
    """A personal preset or the GM's preset published to a session."""

    owner_id: Id
    edition: Key
    active_rules: tuple[CatalogRef | LibraryRef, ...] = ()
    shared_choices: frozenset[LibraryRef] = frozenset()
    limits: SourceLimits | None = None
    allow_personal_homebrew: StrictBool = True

    @model_validator(mode="after")
    def check_references(self):
        exceptions = self.limits.exceptions if self.limits else ()
        for ref in (*self.active_rules, *self.shared_choices, *exceptions):
            if ref.edition != self.edition:
                raise ValueError("Материал другой редакции")
            if isinstance(ref, LibraryRef) and ref.owner_id != self.owner_id:
                raise ValueError("В профиль можно включить только свою личную запись")
        seen = set()
        for rule in self.active_rules:
            if rule.category not in {"ruleset", "rule"}:
                raise ValueError("Активировать можно только набор правил или правило")
            if isinstance(rule, CatalogRef):
                identity = (rule.category, rule.book, rule.entry_id)
            else:
                identity = (rule.category, rule.article_id, rule.variant_id)
            if identity in seen:
                raise ValueError("Правило уже включено в профиль")
            seen.add(identity)
        return self


class SessionRules(Snapshot):
    """Pinned publication. The profile owner is the GM, not the character owner."""

    session_id: Id
    version: Id
    profile: RuleProfile
