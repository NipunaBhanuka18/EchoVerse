"""Phase 3: time-travel checkpoints, scrubbing and forking."""

from app.engine.economy import TICKS_PER_HOUR
from app.engine.history import HISTORY_CAPACITY, Checkpoint, Timeline
from app.schemas.world import GodModeEvent, HistoryFrame, ResourceType, ShockType
from tests.conftest import make_engine, run

H = TICKS_PER_HOUR


def fingerprint(engine) -> str:
    snap = engine.snapshot()
    return snap.model_dump_json(include={"clock", "agents", "market", "history", "trades", "rumors", "boycotts"})


def test_checkpoint_every_game_hour(clock):
    e = make_engine(clock)
    assert e.timeline.ticks == [0]  # Day 1 06:00 is always forkable
    run(e, clock, 3 * H + 10)
    assert e.timeline.ticks == [0, H, 2 * H, 3 * H]
    frames = e.history_timeline().frames
    assert [f.hour for f in frames] == [6, 7, 8, 9]


def test_ring_buffer_is_bounded():
    t = Timeline()
    assert t.capacity == HISTORY_CAPACITY == 240
    frame = HistoryFrame(tick=0, day=1, hour=6, bread_price=4, gdp=0, gini=0, mean_trust=0, boycotts=0)
    for i in range(300):
        t.record(Checkpoint(tick=i, frame=frame, state={}))
    assert len(t) == 240 and t.ticks[0] == 60 and t.ticks[-1] == 299


def test_snapshot_at_shows_the_past(clock):
    e = make_engine(clock)
    run(e, clock, H)
    past = e.snapshot().model_dump_json(include={"agents", "market"})
    run(e, clock, 2 * H)
    view = e.snapshot_at(H)
    assert view is not None and view.clock.tick == H and view.paused
    assert view.model_dump_json(include={"agents", "market"}) == past
    assert e.snapshot_at(H + 1) is None


def test_restore_reproduces_checkpoint_exactly(clock):
    e = make_engine(clock)
    run(e, clock, 2 * H)
    at_2h = fingerprint(e)
    run(e, clock, 3 * H)
    assert e.restore(2 * H) == 3  # checkpoints 3h, 4h, 5h belonged to the abandoned future
    assert fingerprint(e) == at_2h
    assert e.timeline.ticks[-1] == 2 * H
    assert e.history_timeline().markers[-1].kind == "fork"


def test_forks_from_same_point_are_deterministic(clock):
    """Same checkpoint + same seed streams + mock brain ⇒ identical futures."""
    e = make_engine(clock)
    run(e, clock, 4 * H)
    e.restore(2 * H)
    run(e, clock, 5 * H)
    first = fingerprint(e)
    e.restore(2 * H)
    run(e, clock, 5 * H)
    assert fingerprint(e) == first


def test_restore_does_not_alias_the_checkpoint(clock):
    e = make_engine(clock)
    run(e, clock, H)
    e.restore(H)
    e.agents["a01"].wallet = 9999.0
    e.economy.prices[ResourceType.BREAD] = 99.0
    e.restore(H)
    assert e.agents["a01"].wallet != 9999.0
    assert e.economy.prices[ResourceType.BREAD] < 99.0


def test_markers_record_shocks_and_forks(clock):
    e = make_engine(clock)
    run(e, clock, 10)
    e.apply_god_mode(GodModeEvent(type=ShockType.DROUGHT))
    run(e, clock, H)
    kinds = [m.kind for m in e.history_timeline().markers]
    assert "shock" in kinds
    e.restore(0)
    kinds = [m.kind for m in e.history_timeline().markers]
    assert kinds == ["fork"]  # the drought never happened in this timeline
    assert e.shocks == []


def test_unknown_tick_cannot_be_restored(clock):
    e = make_engine(clock)
    assert e.restore(12345) is None


def test_warmup_records_no_checkpoints_but_tick_zero(clock):
    e = make_engine(clock, warmup=True)
    assert e.timeline.ticks == [0]
