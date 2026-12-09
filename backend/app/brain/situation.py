"""The structured context handed to cognition (mock or LLM).

Built by the engine from authoritative state; cognition never sees internal
handles and can only answer with an `AgentDecision`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.world import AgentDecision, AgentRole, ShockType, Temperament


class Situation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["encounter", "shock", "betrayal", "boycott"]
    tick: int
    day: int
    hour: int

    speaker_id: str
    speaker_name: str
    role: AgentRole
    temperament: Temperament
    traits: list[str]
    bio: str
    hunger: float
    energy: float
    wallet: float
    bread_in_pocket: int
    mood: str
    recent_memories: list[str] = Field(default_factory=list)

    partner_id: str | None = None
    partner_name: str | None = None
    partner_role: AgentRole | None = None
    trust_in_partner: float = 0.0

    bread_price: float
    bread_base_price: float
    ore_price: float
    ore_base_price: float
    tax_rate: float

    shock: ShockType | None = None
    shock_message: str | None = None
    rumor_to_share: str | None = None
    grievance: str | None = None

    @property
    def bread_inflation(self) -> float:
        return self.bread_price / self.bread_base_price


class CognitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    situation: Situation
    decision: AgentDecision
    source: Literal["mock", "gemini"]
    model: str | None = None
