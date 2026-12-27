"""Banishing Light and the cards like it give back what they exiled.

"…until this enchantment leaves the battlefield" is two abilities in the DSL:
the exile, marked ``until_leaves``, and a `leaves_battlefield` trigger that
returns the card. Five cards had only the first, so the exile was permanent.
"""

from __future__ import annotations

import pytest

from commanderblitz.cards.authoring.verify import residual_text
from commanderblitz.cards.loader import compile_card
from commanderblitz.cards.schema import CardModel
from commanderblitz.engine.enums import ActionKind, DecisionKind, Zone
from commanderblitz.engine.primitives import add_counters
from commanderblitz.engine.zones import destroy
from tests.conftest import action_for_card, oids_of, only_oid, settle_completely

BEAR = "t_bear"
LANDS = ["plains", "island", "swamp"] * 3


def cast_and_choose(game, card_id):
    """Cast ``card_id`` and take the first object for every choice it asks."""
    game.apply(action_for_card(game, ActionKind.CAST, card_id))
    for _ in range(60):
        pending = game.pending()
        busy = game.state.stack or game.state.pending_triggers
        if pending is None or (pending.kind is DecisionKind.PRIORITY and not busy):
            return
        actions = game.legal_actions()
        want = ActionKind.PASS if pending.kind is DecisionKind.PRIORITY else ActionKind.CHOOSE
        game.apply(next((a for a in actions if a.kind is want), actions[0]))


def table(builder, card_id, theirs):
    return (
        builder(players=2)
        .battlefield(0, LANDS)
        .battlefield(1, ["plains", *theirs])
        .hand(0, [card_id, "t_plain_instant"])
        .library(0, ["plains"] * 20)
        .library(1, ["plains"] * 20)
        .build()
    )


@pytest.mark.parametrize(
    "card_id", ["banishing_light", "deputy_of_detention", "mystical_tether", "white_auracite"]
)
def test_the_exiled_card_comes_back(builder, card_id):
    game = table(builder, card_id, [BEAR])
    bear = only_oid(game, BEAR, 1)
    cast_and_choose(game, card_id)
    assert game.state.objects[bear].zone is Zone.EXILE
    destroy(game.state, only_oid(game, card_id, 0))
    game._advance()
    settle_completely(game)
    assert len(oids_of(game, BEAR, 1)) == 1


def test_deputy_of_detention_takes_every_copy(builder):
    game = table(builder, "deputy_of_detention", [BEAR, BEAR, BEAR, "sol_ring"])
    cast_and_choose(game, "deputy_of_detention")
    assert not oids_of(game, BEAR, 1)
    assert len(oids_of(game, "sol_ring", 1)) == 1
    destroy(game.state, only_oid(game, "deputy_of_detention", 0))
    game._advance()
    settle_completely(game)
    assert len(oids_of(game, BEAR, 1)) == 3
    assert len(oids_of(game, "sol_ring", 1)) == 1


def test_constable_of_the_realm_gives_it_back(builder):
    game = (
        builder(players=2)
        .battlefield(0, ["constable_of_the_realm", "plains"])
        .battlefield(1, [BEAR])
        .hand(0, ["t_plain_instant"])
        .library(0, ["plains"] * 20)
        .library(1, ["plains"] * 20)
        .build()
    )
    constable = only_oid(game, "constable_of_the_realm", 0)
    add_counters(game.state, constable, "+1/+1", 1)
    game._advance()
    while game.state.stack or game.state.pending_triggers or game.pending().kind is not DecisionKind.PRIORITY:
        actions = game.legal_actions()
        game.apply(next((a for a in actions if a.targets), actions[0]))
    assert not oids_of(game, BEAR, 1)
    destroy(game.state, constable)
    game._advance()
    settle_completely(game)
    assert len(oids_of(game, BEAR, 1)) == 1


def test_dictate_of_erebos_costs_every_opponent_a_creature(builder):
    game = (
        builder(players=3)
        .battlefield(0, ["dictate_of_erebos", BEAR])
        .battlefield(1, [BEAR, BEAR])
        .battlefield(2, [BEAR, BEAR])
        .hand(0, ["t_plain_instant"])
        .library(0, ["plains"] * 20)
        .library(1, ["plains"] * 20)
        .library(2, ["plains"] * 20)
        .build()
    )
    destroy(game.state, only_oid(game, BEAR, 0))
    game._advance()
    settle_completely(game)
    assert [len(oids_of(game, BEAR, seat)) for seat in (0, 1, 2)] == [0, 1, 1]


def test_the_gate_wants_the_way_back(registry):
    line = (
        "When this enchantment enters, exile target creature an opponent controls until "
        "this enchantment leaves the battlefield."
    )
    exile = {
        "kind": "triggered",
        "text": line,
        "trigger": {"event": "self_enters", "source": "self"},
        "targets": [
            {
                "id": "t1",
                "kind": "permanent",
                "count": 1,
                "selector": {
                    "zone": "battlefield",
                    "controller": "opponent",
                    "types": ["Creature"],
                },
            }
        ],
        "effects": [{"op": "exile", "objects": {"target": "t1"}, "until_leaves": True}],
    }
    card = compile_card(
        CardModel.model_validate(
            {"id": "t_light", "name": "Test", "types": ["Enchantment"], "abilities": [exile]}
        )
    )
    assert residual_text(card, line)
