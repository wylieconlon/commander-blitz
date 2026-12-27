"""Cards that print "enter" and "tapped" in one sentence and do not enter tapped.

`proxy.py` read any such sentence as "this card enters tapped" and consumed it,
and the residual gate let the replacement claim it. Primeval Titan, Seal Away and
Kismet shipped entering tapped, with the printed ability gone.
"""

from __future__ import annotations

import pytest

from commanderblitz.cards.authoring.verify import residual_text
from commanderblitz.cards.proxy import itself_enters_tapped
from commanderblitz.engine.enums import ActionKind, DecisionKind, Zone
from commanderblitz.engine.zones import destroy
from tests.cards.test_zurgo_deck import attack_with, cast, oids_of, only_oid, settle
from tests.conftest import _default_answer, action_for_card

BEAR = "t_bear"
LANDS = ["plains", "island", "swamp", "mountain", "forest"] * 2


def table(builder, hand, *, mine=(), theirs=()):
    return (
        builder(players=2)
        .battlefield(0, [*LANDS, *mine])
        .battlefield(1, ["plains", *theirs])
        .hand(0, [*hand, "t_plain_instant"])
        .hand(1, ["t_plain_instant"])
        .library(0, ["plains"] * 20)
        .library(1, ["plains"] * 20)
        .active(0)
        .max_turns(6)
        .build()
    )


def cast_and_accept(game, card):
    """Cast ``card``, say yes to every "you may" and find as much as it allows."""
    game.apply(action_for_card(game, ActionKind.CAST, card))
    while game.state.stack or game.state.pending_triggers or (
        game.pending().kind is not DecisionKind.PRIORITY
    ):
        actions = game.legal_actions()
        wanted = [a for a in actions if a.kind in (ActionKind.YES, ActionKind.CHOOSE)]
        game.apply(wanted[0] if wanted else _default_answer(game, game.pending()))


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("Jungle Hollow", "This land enters tapped."),
        ("Teferi's Isle", "Teferi's Isle enters tapped."),
        ("Grimgrin, Corpse-Born", "Grimgrin enters tapped and doesn't untap during your untap step."),
        ("Lazotep Archway", "Lazotep Archway enters the battlefield tapped."),
        ("Minas Tirith", "Minas Tirith enters tapped unless you control a legendary creature."),
        ("Steam Vents", "As this land enters, you may pay 2 life. If you don't, it enters tapped."),
    ],
)
def test_a_card_that_enters_tapped_itself(name, line):
    assert itself_enters_tapped(line, name)


@pytest.mark.parametrize(
    ("name", "line"),
    [
        (
            "Primeval Titan",
            "Whenever this creature enters or attacks, you may search your library for up to "
            "two land cards, put them onto the battlefield tapped, then shuffle.",
        ),
        (
            "Seal Away",
            "When this enchantment enters, exile target tapped creature an opponent controls "
            "until this enchantment leaves the battlefield.",
        ),
        ("Kismet", "Artifacts, creatures, and lands your opponents control enter tapped."),
        ("Amulet of Vigor", "Whenever a permanent you control enters tapped, untap it."),
        (
            "Kari Zev, Skyship Raider",
            "Whenever Kari Zev attacks, create Ragavan, a legendary 2/1 red Monkey creature "
            "token. Ragavan enters tapped and attacking. Exile that token at end of combat.",
        ),
        ("Foot Ninjas", "Sneak {3}{W/B} (You may cast this spell. It enters tapped and attacking.)"),
    ],
)
def test_a_card_that_only_mentions_it(name, line):
    assert not itself_enters_tapped(line, name)


def test_the_gate_leaves_the_line_unclaimed(registry):
    """The replacement may claim only its own sentence."""
    tapland = registry.get("jungle_hollow")
    line = "When this enchantment enters, exile target tapped creature an opponent controls."
    assert residual_text(tapland, line)


class TestTheCardsThatLostTheirAbility:
    @pytest.mark.parametrize("card", ["primeval_titan", "seal_away", "kismet", "shuttle_crew"])
    def test_they_enter_untapped(self, builder, card):
        game = table(builder, [card])
        cast(game, card)
        assert not game.state.objects[only_oid(game, card, 0)].tapped

    def test_primeval_titan_finds_two_tapped_lands(self, builder):
        game = table(builder, ["primeval_titan"])
        old = set(oids_of(game, "plains", 0))
        cast_and_accept(game, "primeval_titan")
        found = set(oids_of(game, "plains", 0)) - old
        assert len(found) == 2
        assert all(game.state.objects[o].tapped for o in found)

    def test_seal_away_exiles_a_tapped_creature_until_it_leaves(self, builder):
        game = table(builder, ["seal_away"], theirs=[BEAR])
        bear = only_oid(game, BEAR, 1)
        game.state.objects[bear].tapped = True
        cast(game, "seal_away")
        assert game.state.objects[bear].zone is Zone.EXILE
        destroy(game.state, only_oid(game, "seal_away", 0))
        game._advance()
        settle(game)
        assert game.state.objects[bear].zone is Zone.BATTLEFIELD

    def test_seal_away_cannot_exile_an_untapped_one(self, builder):
        game = table(builder, ["seal_away"], theirs=[BEAR])
        cast(game, "seal_away")
        assert only_oid(game, BEAR, 1) in game.state.battlefield

    def test_shuttle_crew_shoots_a_tapped_creature(self, builder):
        game = table(builder, ["shuttle_crew"], theirs=[BEAR])
        game.state.objects[only_oid(game, BEAR, 1)].tapped = True
        cast(game, "shuttle_crew")
        assert not oids_of(game, BEAR, 1)

    def test_amulet_of_vigor_untaps_what_enters_tapped(self, builder):
        game = table(builder, ["primeval_titan"], mine=["amulet_of_vigor"])
        old = set(oids_of(game, "plains", 0))
        cast_and_accept(game, "primeval_titan")
        found = set(oids_of(game, "plains", 0)) - old
        assert len(found) == 2
        assert not any(game.state.objects[o].tapped for o in found)

    @pytest.mark.parametrize(
        ("source", "mine", "theirs"),
        [("root_maze", True, True), ("orb_of_dreams", True, True), ("kismet", False, True)],
    )
    def test_the_others_enter_tapped(self, builder, source, mine, theirs):
        """Who the static taps, by casting the same artifact from each side."""
        for side, tapped in ((0, mine), (1, theirs)):
            fields = {"mine": [source]} if side == 0 else {"theirs": [source]}
            game = table(builder, ["sol_ring"], **fields)
            cast(game, "sol_ring")
            assert game.state.objects[only_oid(game, "sol_ring", 0)].tapped is tapped

    def test_kari_zev_attacks_with_ragavan(self, builder):
        game = table(builder, [], mine=["kari_zev_skyship_raider"])
        attack_with(game, only_oid(game, "kari_zev_skyship_raider", 0))
        ragavan = game.state.objects[only_oid(game, "ragavan_2_1_r", 0)]
        assert ragavan.tapped


def three_players(builder, hand, *, graveyard=(), lands=(10, 1, 12)):
    game = builder(players=3).hand(0, [*hand, "t_plain_instant"]).graveyard(0, list(graveyard))
    for seat, count in enumerate(lands):
        game.battlefield(seat, LANDS if seat == 0 else ["plains"] * count)
        game.library(seat, ["plains"] * 20)
    return game.active(0).max_turns(6).build()


class TestTheCardsWithALoopOrACount:
    @pytest.mark.parametrize(
        ("graveyard", "tokens"),
        [(["forest", "island"], 2), ([BEAR, "sol_ring"], 1), ([], 0)],
    )
    def test_sin_repeats_only_after_a_land(self, builder, graveyard, tokens):
        game = three_players(builder, ["sin_spira_s_punishment"], graveyard=graveyard)
        cast_and_accept(game, "sin_spira_s_punishment")
        made = [o for o in game.state.battlefield_objects(0) if o.is_token]
        assert len(made) == tokens
        assert all(o.tapped for o in made)
        assert len(game.state.players[0].graveyard) == len(graveyard) - tokens

    def test_scholarship_sponsor_lets_each_player_catch_up(self, builder):
        game = three_players(builder, ["scholarship_sponsor"])
        cast_and_accept(game, "scholarship_sponsor")
        assert [len(game.state.players[seat].library) for seat in range(3)] == [18, 9, 20]

    def test_rendmaw_gives_everyone_a_bird(self, builder):
        """An artifact creature has two card types, and an artifact has one."""
        game = three_players(builder, ["rendmaw_creaking_nest", "ornithopter", "sol_ring"])
        for card, birds in (("rendmaw_creaking_nest", 1), ("ornithopter", 2), ("sol_ring", 2)):
            cast_and_accept(game, card)
            for seat in range(3):
                made = [game.state.objects[o] for o in oids_of(game, "bird_2_2_b_flying", seat)]
                assert len(made) == birds
                assert all(o.tapped and o.goaded_by for o in made)

    def test_deep_gnome_terramancer_ignores_a_played_land(self, builder):
        game = (
            builder(players=2)
            .battlefield(0, [*LANDS, "deep_gnome_terramancer"])
            .battlefield(1, LANDS)
            .hand(0, ["t_plain_instant"])
            .hand(1, ["forest", "rampant_growth", "rampant_growth", "t_plain_instant"])
            .library(0, ["plains"] * 20)
            .library(1, ["plains"] * 20)
            .active(1)
            .max_turns(6)
            .build()
        )
        game.apply(action_for_card(game, ActionKind.PLAY_LAND, "forest"))
        assert not game.state.stack
        for _ in range(2):  # Once each turn, so the second one finds nothing.
            cast_and_accept(game, "rampant_growth")
            assert len(game.state.players[0].library) == 19
