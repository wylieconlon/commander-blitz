"""A permanent that enters tapped only when it enters as a copy.

"You may have this land enter **tapped** as a copy of any land on the
battlefield." (Vesuva) Being tapped is part of the choice, so a Vesuva whose
controller declines enters untapped. The three printed cards are played here
rather than shapes of them, because all three once shipped entering tapped with
no copy at all.
"""

from __future__ import annotations

import pytest

from commanderblitz.cards.loader import compile_card
from commanderblitz.cards.schema import CardModel
from commanderblitz.engine.enums import ActionKind, DecisionKind, Step, Zone
from commanderblitz.engine.errors import DslError
from tests.conftest import only_oid, pass_until

BEAR = "t_bear"


def play(game, card_id, *, copy):
    """Play ``card_id`` from hand, and take the first choice of everything asked."""
    game.apply(
        next(
            a
            for a in game.legal_actions()
            if a.kind in (ActionKind.CAST, ActionKind.PLAY_LAND)
            and game.state.objects[a.source].def_id == card_id
        )
    )
    for _ in range(40):
        pending = game.pending()
        if pending is None or pending.kind is DecisionKind.PRIORITY:
            break
        actions = game.legal_actions()
        if pending.kind is DecisionKind.MAY:
            want = ActionKind.YES if copy else ActionKind.NO
        else:
            want = ActionKind.CHOOSE
        game.apply(next((a for a in actions if a.kind is want), actions[0]))
    pass_until(game, lambda g: not g.state.stack and not g.state.pending_triggers)


def position(builder, hand, *, theirs=(), graveyard=()):
    game = (
        builder(players=2)
        .battlefield(0, ["island", "island", "island", "swamp", "swamp", "swamp"])
        .battlefield(1, list(theirs))
        .graveyard(1, list(graveyard))
        .hand(0, [hand])
        .library(0, ["forest"] * 20)
        .library(1, ["forest"] * 20)
        .step(Step.PRECOMBAT_MAIN)
        .build(advance=False)
    )
    game._advance()
    return game


def permanent(game, card_id):
    return game.state.objects[only_oid(game, card_id, 0)]


@pytest.mark.parametrize(
    ("card", "board"),
    [
        ("vesuva", {"theirs": ["mountain"]}),
        ("echoing_deeps", {"graveyard": ["mountain"]}),
    ],
)
class TestALandThatEntersTappedAsACopy:
    def test_the_copy_enters_tapped(self, builder, card, board):
        game = position(builder, card, **board)
        play(game, card, copy=True)
        land = permanent(game, card)
        face = game.state.card_of(land)
        assert land.tapped
        assert face.name != game.state.registry.get(card).name
        assert ("Cave" in face.subtypes) == (card == "echoing_deeps")

    def test_a_declined_copy_enters_untapped(self, builder, card, board):
        game = position(builder, card, **board)
        play(game, card, copy=False)
        land = permanent(game, card)
        assert not land.tapped
        assert game.state.card_of(land).name == game.state.registry.get(card).name


class TestCallidusAssassin:
    def test_it_copies_the_creature_and_destroys_the_original(self, builder):
        game = position(builder, "callidus_assassin", theirs=[BEAR])
        bear = only_oid(game, BEAR, 1)
        play(game, "callidus_assassin", copy=True)
        assassin = permanent(game, "callidus_assassin")
        assert assassin.tapped
        assert game.state.card_of(assassin).name == game.state.registry.get(BEAR).name
        assert game.state.objects[bear].zone is Zone.GRAVEYARD

    def test_declined_it_enters_untapped_and_destroys_nothing(self, builder):
        game = position(builder, "callidus_assassin", theirs=[BEAR])
        play(game, "callidus_assassin", copy=False)
        assert not permanent(game, "callidus_assassin").tapped
        assert only_oid(game, BEAR, 1) in game.state.battlefield


def test_only_a_copy_reads_the_key(registry):
    with pytest.raises(DslError, match="self_enters_tapped"):
        compile_card(
            CardModel.model_validate(
                {
                    "id": "t_tapped_key",
                    "name": "Test",
                    "types": ["Land"],
                    "replacements": [{"event": "self_enters_with_counters", "tapped": True}],
                }
            )
        )
