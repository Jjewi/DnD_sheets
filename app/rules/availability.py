"""Check game rules after the server has established access and provenance."""

from ..rule_profiles import CatalogRef, LibraryRef, RuleProfile


def can_choose(profile: RuleProfile, entry: CatalogRef | LibraryRef, *, player_id: int) -> bool:
    """Check one selectable option. Active rules are inherited separately."""
    if entry.edition != profile.edition:
        return False

    if isinstance(entry, LibraryRef):
        if entry in profile.shared_choices:
            return True
        return profile.allow_personal_homebrew and entry.owner_id == player_id

    limits = profile.limits
    if limits is None or entry in limits.exceptions:
        return True

    books = limits.books
    for override in limits.categories:
        if override.category == entry.category:
            books = override.books
            break
    return books is None or entry.book in books
