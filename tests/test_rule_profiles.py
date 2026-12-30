import pytest
from pydantic import ValidationError

from app.rule_profiles import (
    CatalogRef,
    CategoryBooks,
    LibraryRef,
    RuleProfile,
    SessionRules,
    SourceLimits,
)
from app.rules.availability import can_choose

GM = 1
PLAYER = 2
WARLOCK = CatalogRef(edition="5e14", category="class", book="PHB", entry_id="warlock", version=1)
HEXBLADE = CatalogRef(
    edition="5e14", category="subclass", book="XGE", entry_id="hexblade", version=1
)
RACE = LibraryRef(edition="5e14", category="race", article_id=10, version=1, owner_id=GM)
HOUSE_RULE = LibraryRef(edition="5e14", category="rule", article_id=2, version=3, owner_id=GM)
CORE = CatalogRef(edition="5e14", category="ruleset", book="PHB", entry_id="core", version=1)


def profile(**options):
    return RuleProfile(owner_id=GM, edition="5e14", **options)


def test_open_profile_does_not_enable_other_editions_or_share_private_content():
    rules = profile(active_rules=(CORE,))
    assert can_choose(rules, WARLOCK, player_id=PLAYER)
    assert can_choose(rules, HEXBLADE, player_id=PLAYER)
    assert not can_choose(rules, WARLOCK.model_copy(update={"edition": "5e24"}), player_id=PLAYER)
    assert not can_choose(rules, RACE, player_id=PLAYER)
    assert can_choose(rules, RACE, player_id=GM)
    assert rules.active_rules == (CORE,)


def test_book_limits_apply_to_each_choice_independently():
    rules = profile(
        limits=SourceLimits(
            books={"PHB"},
            categories=(
                CategoryBooks(category="subrace", books=set()),
                CategoryBooks(category="subclass", books=None),
                CategoryBooks(category="spell", books={"XGE"}),
            ),
        )
    )
    assert can_choose(rules, WARLOCK, player_id=PLAYER)
    assert can_choose(rules, HEXBLADE, player_id=PLAYER)
    assert not can_choose(rules, HEXBLADE.model_copy(update={"category": "feat"}), player_id=PLAYER)
    assert not can_choose(
        rules, WARLOCK.model_copy(update={"category": "subrace"}), player_id=PLAYER
    )
    assert not can_choose(rules, WARLOCK.model_copy(update={"category": "spell"}), player_id=PLAYER)
    assert can_choose(rules, HEXBLADE.model_copy(update={"category": "spell"}), player_id=PLAYER)


def test_exception_allows_one_pinned_choice_without_enabling_the_book():
    rules = profile(limits=SourceLimits(books=set(), exceptions={HEXBLADE}))
    assert can_choose(rules, HEXBLADE, player_id=PLAYER)
    assert not can_choose(rules, HEXBLADE.model_copy(update={"version": 2}), player_id=PLAYER)
    assert not can_choose(
        rules, HEXBLADE.model_copy(update={"entry_id": "other"}), player_id=PLAYER
    )
    assert not can_choose(rules, WARLOCK, player_id=PLAYER)
    assert rules.active_rules == ()


def test_publication_pins_active_rules_and_separates_them_from_shared_choices():
    active = [CORE, HOUSE_RULE]
    choices = [RACE]
    publication = SessionRules(
        session_id=4,
        version=5,
        profile=profile(active_rules=active, shared_choices=choices, allow_personal_homebrew=False),
    )
    active.clear()
    choices.clear()
    restored = SessionRules.model_validate_json(publication.model_dump_json())
    assert restored == publication
    rules = restored.profile
    assert rules.active_rules == (CORE, HOUSE_RULE)
    assert rules.shared_choices == {RACE}
    assert can_choose(rules, RACE, player_id=PLAYER)
    assert not can_choose(rules, RACE.model_copy(update={"version": 2}), player_id=PLAYER)
    assert not can_choose(rules, RACE.model_copy(update={"owner_id": PLAYER}), player_id=PLAYER)
    assert not can_choose(rules, HOUSE_RULE, player_id=PLAYER)
    with pytest.raises(ValidationError):
        rules.allow_personal_homebrew = True


@pytest.mark.parametrize(
    "options",
    [
        {"active_rules": [CORE, CORE.model_copy(update={"version": 2})]},
        {"active_rules": [HOUSE_RULE, HOUSE_RULE]},
        {"active_rules": [WARLOCK]},
        {"active_rules": [HOUSE_RULE.model_copy(update={"owner_id": PLAYER})]},
        {"shared_choices": [RACE.model_copy(update={"owner_id": PLAYER})]},
        {"shared_choices": [RACE.model_copy(update={"edition": "5e24"})]},
        {"limits": {"exceptions": [HEXBLADE.model_copy(update={"edition": "5e24"})]}},
        {"limits": {"categories": [{"category": "race", "books": []}] * 2}},
        {"limits": {"books": [" "]}},
        {"limits": {"books": [], "typo": 1}},
        {"active_rules": [dict(HOUSE_RULE, book="PHB")]},
    ],
)
def test_invalid_profile_is_rejected(options):
    with pytest.raises(ValidationError):
        profile(**options)
