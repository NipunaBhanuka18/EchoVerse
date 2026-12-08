"""The 16 founding residents of EchoVerse. Pure data — no behavior."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.world import AgentRole, Temperament

R, T = AgentRole, Temperament


@dataclass(frozen=True, slots=True)
class Schedule:
    wake: int
    work_start: int
    work_end: int
    sleep: int


DAY = Schedule(6, 8, 17, 22)
MARKET_HOURS = Schedule(5, 6, 18, 22)  # stalls open for the breakfast rush
NIGHT_WATCH = Schedule(14, 22, 6, 10)
PRESS = Schedule(8, 10, 18, 0)


@dataclass(frozen=True, slots=True)
class ResidentSeed:
    id: str
    name: str
    role: AgentRole
    temperament: Temperament
    traits: tuple[str, ...]
    bio: str
    wallet: float
    bread: int
    schedule: Schedule = DAY
    greed: float | None = None  # overrides the temperament default


RESIDENTS: tuple[ResidentSeed, ...] = (
    # Farmers
    ResidentSeed("a01", "Mara Fenwick", R.FARMER, T.CHEERFUL, ("hardworking", "generous"),
                 "Third-generation wheat farmer who bakes for the whole street.", 60, 1),
    ResidentSeed("a02", "Tobias Reed", R.FARMER, T.GRUMPY, ("stubborn", "frugal"),
                 "Distrusts merchants and counts every coin twice.", 85, 1),
    ResidentSeed("a03", "Lena Okafor", R.FARMER, T.ANXIOUS, ("careful", "weather-watcher"),
                 "Keeps a rain journal and fears the next drought.", 45, 1),
    ResidentSeed("a04", "Pip Haldane", R.FARMER, T.GOSSIPY, ("chatty", "curious"),
                 "Knows everyone's business by noon.", 50, 1),
    # Miners
    ResidentSeed("a05", "Garrick Stone", R.MINER, T.STOIC, ("strong", "loyal"),
                 "Has worked the deep seam for twenty years without complaint.", 70, 1),
    ResidentSeed("a06", "Sasha Vey", R.MINER, T.AMBITIOUS, ("risk-taker", "dreamer"),
                 "Convinced the mother lode is one shift away.", 40, 1),
    ResidentSeed("a07", "Dunstan Pike", R.MINER, T.GRUMPY, ("cynical", "tired"),
                 "Thinks the town treasury is rigged against miners.", 55, 1),
    ResidentSeed("a08", "Iris Cole", R.MINER, T.CHEERFUL, ("optimistic", "singer"),
                 "Sings in the tunnels to keep spirits up.", 50, 1),
    # Merchants
    ResidentSeed("a09", "Cyrus Vantablack", R.MERCHANT, T.AMBITIOUS, ("shrewd", "persuasive"),
                 "Runs the biggest stall and wants a monopoly on bread.", 160, 1, MARKET_HOURS, 0.85),
    ResidentSeed("a10", "Nell Ashby", R.MERCHANT, T.CHEERFUL, ("fair", "sociable"),
                 "Prices honestly and remembers every customer's name.", 120, 1, MARKET_HOURS, 0.1),
    ResidentSeed("a11", "Otto Brandt", R.MERCHANT, T.ANXIOUS, ("meticulous", "nervous"),
                 "Watches prices like a hawk and panics at every dip.", 110, 1, MARKET_HOURS),
    # Guards
    ResidentSeed("a12", "Captain Rhea Thorn", R.GUARD, T.STOIC, ("disciplined", "just"),
                 "Keeps the peace in the square and trusts facts over talk.", 90, 1),
    ResidentSeed("a13", "Bram Holt", R.GUARD, T.GRUMPY, ("suspicious", "blunt"),
                 "Walks the night watch and suspects everyone.", 75, 1, NIGHT_WATCH),
    ResidentSeed("a14", "Wes Marlow", R.GUARD, T.GOSSIPY, ("friendly", "nosy"),
                 "Hears every rumor on patrol and repeats most of them.", 70, 1),
    # Journalists
    ResidentSeed("a15", "Juno Park", R.JOURNALIST, T.AMBITIOUS, ("investigative", "sharp"),
                 "Editor of the EchoVerse Herald, hunting for a scoop.", 80, 1, PRESS),
    ResidentSeed("a16", "Felix Moreau", R.JOURNALIST, T.GOSSIPY, ("dramatic", "witty"),
                 "Writes the Herald's gossip column and loves a headline.", 65, 1, PRESS),
)
