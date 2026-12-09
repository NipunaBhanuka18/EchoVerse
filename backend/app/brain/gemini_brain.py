"""Live cognition via Google Gemini structured outputs.

Only ever invoked by the gatekeeper. Returns a validated `AgentDecision`
plus token usage so the gatekeeper can meter real cost.
"""

from __future__ import annotations

from dataclasses import dataclass

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.brain.situation import Situation
from app.schemas.world import AgentDecision, DecisionAction


class AgentDecisionWire(BaseModel):
    """Wire-format twin of `AgentDecision` for Gemini's `response_schema`.

    Identical fields, but *without* `extra="forbid"`: the Gemini Developer API
    rejects the `additionalProperties` key that `extra="forbid"` emits
    (400 "Unknown name additional_properties"). Strictness is not lost — every
    reply is re-validated against the strict `AgentDecision` before use, and a
    test keeps the two models' fields in lock-step.
    """

    action: DecisionAction = Field(description="High-level intent for the next game hour.")
    dialogue: str = Field(max_length=160, description="One short line spoken aloud, in character.")
    social_post: str | None = Field(
        default=None, max_length=240, description="Optional post for the town feed, or null."
    )
    trust_delta: float = Field(
        ge=-1.0, le=1.0, description="Change in trust toward the other party (-1..1)."
    )

THINKING_LEVEL = types.ThinkingLevel.MINIMAL

SYSTEM_PROMPT = (
    "You are the inner voice of one resident of EchoVerse, a small simulated town "
    "with a live economy. Stay in character. Reply ONLY with the JSON decision. "
    "`action` is an intent for the next hour; you cannot move or spend money directly. "
    "`dialogue` is one short spoken line (<=25 words). `social_post` is an optional short "
    "post for the town feed (null unless you have something worth broadcasting). "
    "`trust_delta` is how this moment changes your trust in the other person (-1..1, "
    "usually small, 0 if alone)."
)


@dataclass(slots=True)
class LLMReply:
    decision: AgentDecision
    prompt_tokens: int
    output_tokens: int


def build_prompt(s: Situation) -> str:
    lines = [
        f"Time: day {s.day}, {s.hour:02d}:00.",
        f"You are {s.speaker_name}, a {s.temperament.value} {s.role.value}. "
        f"Traits: {', '.join(s.traits)}. {s.bio}",
        f"Your state: hunger {s.hunger:.0f}/100, energy {s.energy:.0f}/100, "
        f"wallet {s.wallet:.1f} coins, {s.bread_in_pocket} bread in pocket, mood {s.mood}.",
        f"Market: bread {s.bread_price:.2f}c (normal {s.bread_base_price:.0f}c), "
        f"ore {s.ore_price:.2f}c (normal {s.ore_base_price:.0f}c), tax {s.tax_rate:.0%}.",
    ]
    if s.recent_memories:
        lines.append("Recent memories: " + " | ".join(s.recent_memories[-4:]))
    if s.kind == "shock" and s.shock:
        lines.append(f"BREAKING EVENT: {s.shock.value}" + (f' — "{s.shock_message}"' if s.shock_message else ""))
        lines.append("React to this event.")
    if s.kind == "betrayal" and s.partner_name:
        lines.append(f"You were just cheated in a market trade by {s.partner_name}: {s.grievance} "
                     "React in character: accuse them, and decide whether to call them out publicly.")
    if s.kind == "boycott" and s.partner_name:
        lines.append(f"TOWN NEWS: villagers have declared a trade boycott against the merchant "
                     f"{s.partner_name}. {s.grievance} Write a short news bulletin about it as "
                     "`social_post` and a one-line spoken reaction as `dialogue`.")
    elif s.partner_name:
        lines.append(
            f"You just bumped into {s.partner_name} ({s.partner_role.value if s.partner_role else '?'}); "
            f"your trust in them is {s.trust_in_partner:+.2f}."
        )
    if s.rumor_to_share:
        lines.append(f'You know a rumor they have not heard: "{s.rumor_to_share}". '
                     "Choose action spread_rumor if you want to pass it on.")
    return "\n".join(lines)


def build_config() -> types.GenerateContentConfig:
    """The exact request config sent to Gemini (asserted offline in tests)."""
    return types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=AgentDecisionWire,
        temperature=0.9,
        max_output_tokens=256,
        # Gemini 3.x rejects `thinking_budget=0` (400 INVALID_ARGUMENT); the
        # cheapest supported setting is the `minimal` thinking level.
        thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL),
    )


class GeminiBrain:
    def __init__(self, api_key: str, timeout_s: float) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
        )

    async def decide(self, s: Situation, model: str) -> LLMReply:
        resp = await self._client.aio.models.generate_content(
            model=model, contents=build_prompt(s), config=build_config()
        )
        # Never trust the SDK's parse blindly: re-validate against the strict model.
        if isinstance(resp.parsed, AgentDecisionWire):
            decision = AgentDecision.model_validate(resp.parsed.model_dump())
        else:
            decision = AgentDecision.model_validate_json(resp.text or "")
        usage = resp.usage_metadata
        return LLMReply(
            decision=decision,
            prompt_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))
            if usage else 0,
        )

    async def aclose(self) -> None:
        await self._client.aio.aclose()
