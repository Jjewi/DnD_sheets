"""Adapter for passive numeric grants. Equipment placement belongs to the inventory."""

from uuid import UUID

from pydantic import StrictBool

from .calculation import Effect, Inputs, Label, Modifier


class EquipmentSource(Inputs):
    """Server-resolved state of one instance, never accepted as a player build."""

    instance_id: UUID
    name: Label
    equipped: StrictBool
    attuned: StrictBool
    passive: tuple[Modifier, ...] = ()
    requires_attunement: tuple[Modifier, ...] = ()

    def effects(self) -> list[Effect]:
        if not self.equipped:
            return []
        modifiers = self.passive + (self.requires_attunement if self.attuned else ())
        return [
            Effect(
                key=f"equipment:{self.instance_id}:{index}",
                origin="equipment",
                source=self.name,
                **modifier.model_dump(),
            )
            for index, modifier in enumerate(modifiers)
        ]
