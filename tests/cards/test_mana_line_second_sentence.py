"""Mana abilities whose line goes on after the mana.

"{T}: Add {C}{C}{C}. Spend this mana only to cast artifact spells." The ability
quoted the whole line and only added the mana, and the residual gate took the
quote as proof. Mishra's Workshop paid for anything, Ancient Tomb was free, and
the three Urza lands made {C} each however many of them were in play.
"""

from __future__ import annotations

import pytest

from commanderblitz.cards.authoring.verify import residual_text
from commanderblitz.cards.loader import compile_card
from commanderblitz.cards.schema import CardModel
from commanderblitz.engine.costs import activate_mana_ability, available_mana
from commanderblitz.engine.enums import ActionKind, DecisionKind
from commanderblitz.engine.structs import TargetRef
from tests.conftest import action_for_card, keywords, only_oid, pass_until, settle_completely

FODDER = "t_bear"
X_SPELL = "walking_ballista"  # {X}{X}
DRAGON = "gadrak_the_crown_scourge"  # {2}{R}, as Gray Ogre is


def board(builder, mine, hand=(), theirs=()):
    return (
        builder(players=2)
        .battlefield(0, list(mine))
        .battlefield(1, list(theirs))
        .hand(0, [*hand, "t_plain_instant"])
        .library(0, ["forest"] * 20)
        .library(1, ["forest"] * 20)
        .build()
    )


def castable(game, card_id):
    return any(
        a.kind is ActionKind.CAST and game.state.objects[a.source].def_id == card_id
        for a in game.legal_actions()
    )


def cast(game, card_id):
    """Cast and resolve. A board keeps one land untapped for `t_plain_instant`:
    with nothing left to do, the engine passes on into the next turn."""
    game.apply(action_for_card(game, ActionKind.CAST, card_id))
    settle_completely(game)


@pytest.mark.parametrize(
    ("source", "pays", "refuses"),
    [
        ("mishra_s_workshop", "worn_powerstone", "glaring_fleshraker"),
        ("ancient_ziggurat", "llanowar_elves", "ponder"),
        ("ancient_ziggurat", "llanowar_elves", "sol_ring"),
        ("oaken_siren", "sol_ring", "ponder"),
        ("ixalli_s_lorekeeper", None, "llanowar_elves"),
        ("omen_hawker", None, "sol_ring"),
        ("pillar_of_the_paruns", None, "sol_ring"),
    ],
)
def test_what_the_mana_may_be_spent_on(builder, source, pays, refuses):
    game = board(builder, [source], hand=[c for c in (pays, refuses) if c])
    assert not castable(game, refuses)
    if pays:
        assert castable(game, pays)


@pytest.mark.parametrize(
    ("source", "spell", "life"),
    [("ancient_tomb", "worn_powerstone", -2), ("pristine_talisman", "sol_ring", 1)],
)
def test_the_mana_costs_or_gains_life(builder, source, spell, life):
    extra = ["wastes"] if source == "ancient_tomb" else []
    game = board(builder, [source, *extra], hand=[spell])
    before = game.state.players[0].life
    cast(game, spell)
    assert game.state.players[0].life == before + life


TRON = ["urza_s_mine", "urza_s_power_plant", "urza_s_tower"]


@pytest.mark.parametrize(
    ("mine", "mana"),
    [
        (TRON, 7),
        (TRON[:2], 2),
        (TRON[1:], 2),
        (["leafkin_druid", FODDER, FODDER, FODDER], 2),
        (["leafkin_druid", FODDER, FODDER], 1),
    ],
)
def test_add_more_instead(builder, mine, mana):
    game = board(builder, mine)
    assert available_mana(game.state, 0) == mana


def test_river_of_tears_after_a_land_drop(builder):
    game = board(builder, ["river_of_tears"], hand=["forest", "disfigure", "ponder"])
    assert castable(game, "ponder")
    assert not castable(game, "disfigure")
    game.apply(action_for_card(game, ActionKind.PLAY_LAND, "forest"))
    assert not castable(game, "ponder")


def test_a_land_put_onto_the_battlefield_was_not_played(builder):
    game = board(builder, ["river_of_tears", "forest", "forest"], hand=["rampant_growth", "ponder"])
    game.apply(action_for_card(game, ActionKind.CAST, "rampant_growth"))
    while game.state.stack or game.pending().kind is not DecisionKind.PRIORITY:
        actions = game.legal_actions()
        game.apply(next((a for a in actions if a.kind is ActionKind.CHOOSE), actions[0]))
    assert len(game.state.players[0].library) == 19
    assert castable(game, "ponder")


def test_rainbow_vale_goes_to_an_opponent_at_the_end_step(builder):
    game = board(builder, ["rainbow_vale", "plains"], hand=["sol_ring"])
    vale = only_oid(game, "rainbow_vale", 0)
    activate_mana_ability(game.state, vale, 0, 0)
    cast(game, "sol_ring")
    assert game.state.objects[vale].controller == 0
    pass_until(game, lambda g: g.state.active_player == 1)
    assert game.state.objects[vale].controller == 1


@pytest.mark.parametrize(("spell", "life"), [(DRAGON, 2), ("gray_ogre", 0)])
def test_scaled_nurturer_pays_out_only_for_a_dragon(builder, spell, life):
    game = board(builder, ["scaled_nurturer", "mountain", "mountain", "plains"], hand=[spell])
    activate_mana_ability(game.state, only_oid(game, "scaled_nurturer", 0), 0, 0)
    before = game.state.players[0].life
    cast(game, spell)
    assert game.state.players[0].life == before + life


@pytest.mark.parametrize(("spell", "hasty"), [(DRAGON, True), ("gray_ogre", False)])
def test_the_carnelian_orb_gives_only_a_dragon_haste(builder, spell, hasty):
    game = board(builder, ["carnelian_orb_of_dragonkind", "mountain", "mountain", "plains"], hand=[spell])
    activate_mana_ability(game.state, only_oid(game, "carnelian_orb_of_dragonkind", 0), 0, 0)
    cast(game, spell)
    assert ("haste" in keywords(game, only_oid(game, spell, 0))) is hasty


def test_pyromancers_goggles_copies_the_red_spell(builder):
    game = board(builder, ["pyromancer_s_goggles", "plains"], hand=["lightning_bolt"])
    activate_mana_ability(game.state, only_oid(game, "pyromancer_s_goggles", 0), 0, 0)
    bolt = next(
        a
        for a in game.legal_actions()
        if a.kind is ActionKind.CAST and a.targets == (TargetRef.player(1),)
    )
    game.apply(bolt)
    pass_until(game, lambda g: g.pending().kind is DecisionKind.CHOOSE_MODE)
    game.apply(game.legal_actions()[1])  # The copy may aim at P0 or P1.
    settle_completely(game)
    assert game.state.players[1].life == 40 - 6


def test_brass_infiniscope_pays_out_on_the_next_x_spell(builder):
    game = board(builder, ["brass_infiniscope", "wastes", "wastes", "plains"], hand=[X_SPELL])
    activate_mana_ability(game.state, only_oid(game, "brass_infiniscope", 0), 0, 0)
    cards, life = len(game.state.players[0].hand), game.state.players[0].life
    cast(game, X_SPELL)
    # Cast for X = 2, off {X}{X} and four mana: one card in, one out, one life.
    assert len(game.state.players[0].hand) == cards
    assert game.state.players[0].life == life + 1


def test_the_gate_sees_a_dropped_sentence():
    line = "{T}: Add {C}{C}{C}. Spend this mana only to cast artifact spells."
    ability = {
        "kind": "activated",
        "is_mana_ability": True,
        "text": line,
        "cost": {"tap": True},
        "effects": [{"op": "add_mana", "mana": "{C}{C}{C}"}],
    }
    for restriction, left_over in (({}, True), ({"cast": [["artifact"]]}, False)):
        model = {"id": "t_shop", "name": "Test", "types": ["Land"], "oracle_text": line}
        extra = {"mana_restriction": restriction} if restriction else {}
        card = compile_card(
            CardModel.model_validate({**model, "abilities": [{**ability, **extra}]})
        )
        assert bool(residual_text(card, line)) is left_over
