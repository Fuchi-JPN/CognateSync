"""Acceptance tests for the heads-up Texas Hold'em application."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from flask.testing import FlaskClient
from markupsafe import escape

import app as poker
from app import create_app
from app.i18n import t


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    return str(escape(value))


def make_client(tmp_path: Path) -> FlaskClient:
    """Create a test client backed by an isolated database."""
    return create_app(str(tmp_path / "test.db")).test_client()


def state_of(client: FlaskClient) -> dict:
    """Return the current state from the JSON API."""
    return client.get("/api/state").get_json()


def write_state(db_path: str, state: dict) -> None:
    """Replace the stored game state for scenario setup."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE games SET state = ? WHERE id = 1", (json.dumps(state),))
        conn.commit()
    finally:
        conn.close()


def without_message(state: dict) -> dict:
    """Return the API state without the volatile message field."""
    return {key: value for key, value in state.items() if key != "message"}


def pairs(codes: list[str]) -> list[tuple[int, int]]:
    """Convert card codes into evaluator card pairs."""
    return [poker.CARD_PAIRS[code] for code in codes]


def card_count(page: str, testid: str) -> int:
    """Count card spans inside the container with the given test id."""
    start = page.index(f'data-testid="{testid}"')
    end = page.index("</div>", start)
    return page[start:end].count('class="card')


def fake_cpu_check_call(state: dict) -> tuple[str, int | None]:
    """Return a legal check or call for the CPU."""
    if poker.to_call_amount(state, 1) > 0:
        return "call", None
    return "check", None


def showdown_state(
    player_cards: list[str],
    cpu_cards: list[str],
    board: list[str],
    stacks: list[int] | None = None,
    pot: int = 200,
    committed: list[int] | None = None,
    button: int = 0,
) -> dict:
    """Build a river state ready for a direct showdown call."""
    state = poker.new_game_state("normal")
    state.update(
        {
            "button": button,
            "hand_no": 1,
            "phase": "river",
            "board": board,
            "holes": [player_cards, cpu_cards],
            "deck": [],
            "pot": pot,
            "stacks": stacks if stacks is not None else [1400, 1400],
            "street_bets": [0, 0],
            "committed": committed if committed is not None else [pot // 2, pot // 2],
            "actor": 0,
            "pending": [],
            "last_raise_size": 100,
        }
    )
    return state


def test_evaluator_categories() -> None:
    """The evaluator recognises every hand category."""
    cases = [
        (["AS", "KD", "QH", "9C", "7S", "2D", "3C"], (0, 14, 13, 12, 9, 7), t("hand.high_card")),
        (["AS", "AD", "QH", "9C", "7S", "2D", "3C"], (1, 14, 12, 9, 7), t("hand.one_pair")),
        (["AS", "AD", "QH", "QC", "7S", "2D", "3C"], (2, 14, 12, 7), t("hand.two_pair")),
        (["AS", "AD", "AH", "9C", "7S", "2D", "3C"], (3, 14, 9, 7), t("hand.three_of_a_kind")),
        (["9S", "TD", "JH", "QC", "KS", "2D", "3C"], (4, 13), t("hand.straight")),
        (["AS", "KS", "9S", "5S", "2S", "QD", "JC"], (5, 14, 13, 9, 5, 2), t("hand.flush")),
        (["AS", "AD", "AH", "9C", "9S", "2D", "3C"], (6, 14, 9), t("hand.full_house")),
        (["AS", "AD", "AH", "AC", "9S", "2D", "3C"], (7, 14, 9), t("hand.four_of_a_kind")),
        (["9S", "TS", "JS", "QS", "KS", "2D", "3C"], (8, 13), t("hand.straight_flush")),
        (["AS", "KS", "QS", "JS", "TS", "2D", "3C"], (8, 14), t("hand.royal_flush")),
        (["AS", "2D", "3H", "4C", "5S", "9D", "KC"], (4, 5), t("hand.straight")),
        (["AS", "2S", "3S", "4S", "5S", "9D", "KC"], (8, 5), t("hand.straight_flush")),
    ]
    for codes, expected, name in cases:
        score = poker.best_score(pairs(codes))
        assert score == expected
        assert poker.hand_name(score) == name


def test_evaluator_tie_breaks() -> None:
    """Kickers and pair ranks break ties, while suits do not matter."""
    ace_king = poker.best_score(pairs(["AS", "AD", "KH", "QC", "JS", "2D", "3C"]))
    ace_ten = poker.best_score(pairs(["AS", "AD", "KH", "QC", "TS", "2D", "3C"]))
    assert ace_king[0] == 1
    assert ace_king > ace_ten
    spades = poker.best_score(pairs(["AS", "KS", "QH", "JC", "9D", "2C", "3H"]))
    hearts = poker.best_score(pairs(["AH", "KH", "QS", "JD", "9C", "2S", "3D"]))
    assert spades == hearts
    pair_aces = poker.best_score(pairs(["AS", "AD", "QH", "JC", "9D", "2C", "3H"]))
    pair_kings = poker.best_score(pairs(["KS", "KD", "QH", "JC", "9D", "2C", "3H"]))
    assert pair_aces > pair_kings


def test_best_seven_selects_best_five() -> None:
    """The best five cards are chosen from all seven cards."""
    cards = pairs(["AS", "KS", "QS", "JS", "9S", "AD", "AC"])
    score, five = poker.best_seven(cards)
    assert score == (5, 14, 13, 12, 11, 9)
    assert len(five) == 5
    assert poker.score_five(five) == score
    assert poker.best_score(cards) == score


def test_new_game_initial_state(tmp_path: Path) -> None:
    """A new game starts with blinds posted and the player to act."""
    client = make_client(tmp_path)
    response = client.get("/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert esc(t("spec.message.m001")) in page
    state = state_of(client)
    assert state["stacks"] == [1450, 1400]
    assert state["pot"] == 150
    assert state["board"] == []
    assert len(state["holes"][0]) == 2
    assert state["holes"][1] == ["??", "??"]
    assert state["hand_no"] == 1
    assert state["button"] == 0
    assert state["difficulty"] == "normal"
    assert state["phase"] == "preflop"
    assert state["actor"] == 0
    assert state["to_call"] == 50
    assert state["street_bets"] == [50, 100]
    assert state["legal_actions"] == ["fold", "call", "raise", "allin"]
    assert state["min_raise_to"] == 200
    assert state["max_raise_to"] == 1500
    assert state["hand_over"] is False
    assert state["match_over"] is False
    assert state["winner"] is None
    assert state["showdown"] is False
    assert state["hint"] is None
    assert state["result"] is None
    assert state["message"] == t("spec.message.m001")
    assert t("spec.message.m013") in state["log"]
    assert t("spec.message.m012") in state["log"]
    assert card_count(page, "hole-player") == 2
    assert card_count(page, "board") == 0


def test_index_page_renders_testids_and_cards(tmp_path: Path) -> None:
    """The game page exposes the required test ids and card containers."""
    client = make_client(tmp_path)
    page = client.get("/").get_data(as_text=True)
    testids = [
        "stacks-player",
        "stacks-cpu",
        "pot",
        "phase",
        "hand-no",
        "board",
        "hole-player",
        "hole-cpu",
        "message",
        "hint",
        "equity",
        "hint-action",
        "log",
        "button-new",
        "difficulty",
        "button-fold",
        "button-check",
        "button-call",
        "button-raise",
        "raise-amount",
        "button-allin",
        "button-hint",
        "button-next",
        "button-rules",
    ]
    for testid in testids:
        assert f'data-testid="{testid}"' in page
    assert card_count(page, "hole-player") == 2
    assert card_count(page, "hole-cpu") == 2
    assert card_count(page, "board") == 0
    assert 'name="amount"' in page
    assert 'type="text"' in page
    assert 'name="difficulty"' in page
    assert "<script" not in page


def test_pending_closure_and_raise_reopens_action() -> None:
    """Pending empties when the round closes and a raise reopens the opponent."""
    state = poker.new_game_state("normal")
    poker.start_hand(state, first=True)
    assert state["pending"] == [0, 1]
    assert state["actor"] == 0
    poker.apply_action(state, 0, "call")
    assert state["pending"] == [1]
    assert state["actor"] == 1
    poker.apply_action(state, 1, "raise", 300)
    assert state["pending"] == [0]
    assert state["actor"] == 0
    assert state["last_raise_size"] == 200
    assert state["street_bets"] == [100, 300]
    assert state["pot"] == 400
    poker.apply_action(state, 0, "call")
    assert state["phase"] == "flop"
    assert state["pending"] == [1, 0]
    assert state["actor"] == 1
    assert state["street_bets"] == [0, 0]
    assert state["last_raise_size"] == 100
    assert state["pot"] == 600


def test_hand_flow_actor_order_and_streets(tmp_path: Path, monkeypatch) -> None:
    """Postflop action starts with the big blind and streets reveal cards."""
    monkeypatch.setattr(poker, "cpu_decide", fake_cpu_check_call)
    client = make_client(tmp_path)
    client.get("/")
    client.post("/action", data={"action": "call"})
    flop = state_of(client)
    assert flop["phase"] == "flop"
    assert len(flop["board"]) == 3
    assert flop["pot"] == 200
    assert flop["stacks"] == [1400, 1400]
    assert flop["street_bets"] == [0, 0]
    assert flop["actor"] == 0
    assert flop["to_call"] == 0
    assert flop["legal_actions"] == ["fold", "check", "raise", "allin"]
    assert flop["message"] == t("spec.message.m001")
    assert flop["log"].count(t("log.cpu_check")) == 2
    board_text = " ".join(poker.card_label(card) for card in flop["board"])
    assert t("log.flop", cards=board_text) in flop["log"]
    assert t("spec.message.m004") in flop["log"]
    client.post("/action", data={"action": "check"})
    turn = state_of(client)
    assert turn["phase"] == "turn"
    assert len(turn["board"]) == 4
    assert turn["actor"] == 0
    assert t("spec.message.m003") in turn["log"]
    assert t("log.turn", cards=poker.card_label(turn["board"][3])) in turn["log"]
    client.post("/action", data={"action": "check"})
    river = state_of(client)
    assert river["phase"] == "river"
    assert len(river["board"]) == 5
    assert river["actor"] == 0
    assert t("log.river", cards=poker.card_label(river["board"][4])) in river["log"]
    client.post("/action", data={"action": "check"})
    final = state_of(client)
    assert final["hand_over"] is True
    assert final["showdown"] is True
    assert final["phase"] == "payout"
    assert final["pot"] == 0
    assert sum(final["stacks"]) == 3000
    assert final["result"]["winner"] in (0, 1, "split")
    assert final["result"]["amount"] == 200
    assert final["message"] in (
        t("spec.message.m009"),
        t("spec.message.m010"),
        t("spec.message.m011"),
    )
    assert t("spec.message.m016") in final["log"]
    assert final["actor"] == 0


def test_raise_minimum_and_validation(tmp_path: Path, monkeypatch) -> None:
    """Raises below the minimum or with bad amounts are rejected."""
    monkeypatch.setattr(poker, "cpu_decide", fake_cpu_check_call)
    client = make_client(tmp_path)
    client.get("/")
    before = state_of(client)
    assert before["min_raise_to"] == 200
    cases = [
        ("150", t("spec.message.m018")),
        ("sample", t("spec.message.m018")),
        ("", t("spec.message.m018")),
        ("200.5", t("spec.message.m018")),
        ("100", t("spec.message.m018")),
        ("1501", t("spec.message.m019")),
    ]
    for amount, expected in cases:
        client.post("/action", data={"action": "raise", "amount": amount})
        after = state_of(client)
        assert after["message"] == expected
        assert without_message(after) == without_message(before)
    client.post("/action", data={"action": "raise", "amount": "200"})
    after = state_of(client)
    assert after["message"] == t("spec.message.m001")
    assert after["phase"] == "flop"
    assert after["pot"] == 400
    assert after["stacks"] == [1300, 1300]
    assert len(after["board"]) == 3
    assert after["actor"] == 0
    assert after["to_call"] == 0
    assert t("spec.message.m006") in after["log"]
    assert t("log.cpu_call", amount=100) in after["log"]


def test_short_all_in_raise_is_allowed() -> None:
    """An all-in raise may be smaller than the minimum raise."""
    state = poker.new_game_state("normal")
    state.update(
        {
            "button": 0,
            "hand_no": 1,
            "phase": "preflop",
            "stacks": [100, 2750],
            "pot": 150,
            "street_bets": [50, 100],
            "committed": [50, 100],
            "holes": [["AS", "AD"], ["KH", "KD"]],
            "deck": [],
            "actor": 0,
            "pending": [0, 1],
            "last_raise_size": 100,
        }
    )
    ok, amount, error = poker.validate_player_action(state, "raise", "150")
    assert ok is True
    assert amount == 150
    assert error is None
    ok, _, error = poker.validate_player_action(state, "raise", "120")
    assert ok is False
    assert error == poker.ERROR_RAISE
    ok, _, error = poker.validate_player_action(state, "raise", "151")
    assert ok is False
    assert error == poker.ERROR_CHIPS


def test_action_validation_rules() -> None:
    """Check and call are only valid when the matching rules allow them."""
    state = poker.new_game_state("normal")
    state.update(
        {
            "button": 0,
            "hand_no": 1,
            "phase": "preflop",
            "stacks": [1450, 1400],
            "pot": 150,
            "street_bets": [50, 100],
            "committed": [50, 100],
            "holes": [["AS", "AD"], ["KH", "KD"]],
            "deck": [],
            "actor": 0,
            "pending": [0, 1],
            "last_raise_size": 100,
        }
    )
    ok, _, error = poker.validate_player_action(state, "check", None)
    assert (ok, error) == (False, poker.ERROR_INVALID)
    ok, _, error = poker.validate_player_action(state, "sample", None)
    assert (ok, error) == (False, poker.ERROR_INVALID)
    ok, _, error = poker.validate_player_action(state, "call", None)
    assert (ok, error) == (True, None)
    ok, _, error = poker.validate_player_action(state, "fold", None)
    assert (ok, error) == (True, None)
    ok, _, error = poker.validate_player_action(state, "allin", None)
    assert (ok, error) == (True, None)
    state["street_bets"] = [100, 100]
    ok, _, error = poker.validate_player_action(state, "call", None)
    assert (ok, error) == (False, poker.ERROR_INVALID)
    ok, _, error = poker.validate_player_action(state, "check", None)
    assert (ok, error) == (True, None)
    state["actor"] = 1
    ok, _, error = poker.validate_player_action(state, "fold", None)
    assert (ok, error) == (False, poker.ERROR_INVALID)
    state["actor"] = 0
    state["hand_over"] = True
    ok, _, error = poker.validate_player_action(state, "fold", None)
    assert (ok, error) == (False, poker.ERROR_INVALID)


def test_fold_gives_pot_to_cpu(tmp_path: Path) -> None:
    """Folding ends the hand and awards the pot to the CPU."""
    client = make_client(tmp_path)
    client.get("/")
    response = client.post("/action", data={"action": "fold"}, follow_redirects=True)
    page = response.get_data(as_text=True)
    state = state_of(client)
    assert state["hand_over"] is True
    assert state["showdown"] is False
    assert state["phase"] == "payout"
    assert state["pot"] == 0
    assert state["stacks"] == [1450, 1550]
    assert state["result"] == {"winner": 1, "amount": 150}
    assert state["message"] == t("spec.message.m010")
    assert state["log"][-2:] == [t("spec.message.m002"), t("spec.message.m010")]
    assert state["actor"] == 0
    assert len(state["holes"][1]) == 2
    assert state["holes"][1] != ["??", "??"]
    assert state["legal_actions"] == []
    assert esc(t("spec.message.m010")) in page


def test_cpu_folds_to_player_raise(tmp_path: Path, monkeypatch) -> None:
    """A CPU fold awards the pot to the player."""
    monkeypatch.setattr(poker, "cpu_decide", lambda state: ("fold", None))
    client = make_client(tmp_path)
    client.get("/")
    client.post("/action", data={"action": "raise", "amount": "200"})
    state = state_of(client)
    assert state["hand_over"] is True
    assert state["showdown"] is False
    assert state["result"] == {"winner": 0, "amount": 300}
    assert state["stacks"] == [1600, 1400]
    assert state["message"] == t("spec.message.m009")
    assert state["log"][-3:] == [
        t("spec.message.m006"),
        t("log.cpu_fold"),
        t("spec.message.m009"),
    ]


def test_showdown_winner_pays_pot() -> None:
    """The stronger hand wins the pot at showdown."""
    state = showdown_state(
        ["AS", "AD"], ["KH", "KD"], ["2C", "3D", "7H", "8S", "9C"]
    )
    poker.showdown(state)
    assert state["hand_over"] is True
    assert state["showdown"] is True
    assert state["phase"] == "payout"
    assert state["pot"] == 0
    assert state["stacks"] == [1600, 1400]
    assert state["result"] == {"winner": 0, "amount": 200}
    assert state["message"] == t("spec.message.m009")
    assert t("spec.message.m016") in state["log"]
    assert (
        t("log.showdown", player_hand=t("hand.one_pair"), cpu_hand=t("hand.one_pair"))
        in state["log"]
    )
    assert state["log"][-1] == t("spec.message.m009")
    assert state["match_over"] is False
    assert state["winner"] is None


def test_showdown_tie_splits_pot_with_odd_chip_to_big_blind() -> None:
    """Equal hands split the pot and the odd chip goes to the big blind."""
    board = ["AS", "KS", "QS", "JS", "TS"]
    state = showdown_state(
        ["2C", "3D"],
        ["4H", "5C"],
        board,
        stacks=[1399, 1400],
        pot=201,
        committed=[100, 100],
        button=0,
    )
    poker.showdown(state)
    assert state["result"] == {"winner": "split", "amount": 201}
    assert state["message"] == t("spec.message.m011")
    assert state["stacks"] == [1499, 1501]
    assert state["match_over"] is False
    assert state["log"][-1] == t("spec.message.m011")
    assert (
        t("log.showdown", player_hand=t("hand.royal_flush"), cpu_hand=t("hand.royal_flush"))
        in state["log"]
    )
    other = showdown_state(
        ["2C", "3D"],
        ["4H", "5C"],
        board,
        stacks=[1399, 1400],
        pot=201,
        committed=[100, 100],
        button=1,
    )
    poker.showdown(other)
    assert other["stacks"] == [1500, 1500]
    assert other["result"] == {"winner": "split", "amount": 201}


def test_showdown_cpu_win_ends_match_when_player_is_broke() -> None:
    """A CPU win that empties the player's stack ends the match."""
    state = showdown_state(
        ["KH", "KD"],
        ["AS", "AD"],
        ["2C", "3D", "7H", "8S", "9C"],
        stacks=[0, 1400],
        pot=1600,
        committed=[800, 800],
    )
    poker.showdown(state)
    assert state["result"] == {"winner": 1, "amount": 1600}
    assert state["stacks"] == [0, 3000]
    assert state["match_over"] is True
    assert state["winner"] == 1
    assert state["message"] == t("spec.message.m010")


def test_all_in_runout_returns_excess_and_ends_match() -> None:
    """An all-in runout refunds unmatched chips before the showdown."""
    state = poker.new_game_state("normal")
    state.update(
        {
            "button": 0,
            "hand_no": 1,
            "phase": "preflop",
            "stacks": [1400, 900],
            "pot": 150,
            "street_bets": [50, 100],
            "committed": [50, 100],
            "holes": [["AS", "AD"], ["KH", "KD"]],
            "board": [],
            "deck": ["6S", "5H", "4D", "9C", "8S", "7H", "3D", "2C"],
            "actor": 0,
            "pending": [0, 1],
            "last_raise_size": 100,
        }
    )
    poker.apply_action(state, 0, "allin")
    assert state["actor"] == 1
    assert state["street_bets"] == [1450, 100]
    assert state["pot"] == 1550
    assert state["all_in"] == [True, False]
    assert state["hand_over"] is False
    poker.apply_action(state, 1, "call")
    assert state["hand_over"] is True
    assert state["showdown"] is True
    assert state["board"] == ["2C", "3D", "7H", "8S", "9C"]
    assert state["pot"] == 0
    assert state["result"] == {"winner": 0, "amount": 2000}
    assert state["stacks"] == [2450, 0]
    assert state["match_over"] is True
    assert state["winner"] == 0
    assert state["committed"] == [1000, 1000]
    flop_text = " ".join(poker.card_label(card) for card in ["2C", "3D", "7H"])
    assert t("log.flop", cards=flop_text) in state["log"]
    assert t("log.turn", cards=poker.card_label("8S")) in state["log"]
    assert t("log.river", cards=poker.card_label("9C")) in state["log"]
    assert t("spec.message.m007") in state["log"]
    assert t("spec.message.m016") in state["log"]


def test_next_hand_alternates_button_and_blinds(tmp_path: Path, monkeypatch) -> None:
    """The button alternates and the CPU acts first when it is the small blind."""
    monkeypatch.setattr(poker, "cpu_decide", fake_cpu_check_call)
    client = make_client(tmp_path)
    client.get("/")
    client.post("/action", data={"action": "fold"})
    first = state_of(client)
    assert first["hand_over"] is True
    assert first["stacks"] == [1450, 1550]
    client.post("/next")
    second = state_of(client)
    assert second["hand_no"] == 2
    assert second["button"] == 1
    assert second["phase"] == "preflop"
    assert second["actor"] == 0
    assert second["stacks"] == [1350, 1450]
    assert second["pot"] == 200
    assert second["street_bets"] == [100, 100]
    assert second["to_call"] == 0
    assert second["hand_over"] is False
    assert second["message"] == t("spec.message.m001")
    assert t("spec.message.m012") in second["log"]
    assert t("log.cpu_call", amount=50) in second["log"]
    client.post("/action", data={"action": "fold"})
    folded = state_of(client)
    assert folded["stacks"] == [1350, 1650]
    assert folded["message"] == t("spec.message.m010")
    client.post("/next")
    third = state_of(client)
    assert third["hand_no"] == 3
    assert third["button"] == 0
    assert third["actor"] == 0
    assert third["stacks"] == [1300, 1550]
    assert third["pot"] == 150


def test_next_requires_finished_hand(tmp_path: Path) -> None:
    """Starting the next hand is rejected while a hand is still running."""
    client = make_client(tmp_path)
    client.get("/")
    before = state_of(client)
    client.post("/next")
    after = state_of(client)
    assert after["message"] == t("spec.message.m008")
    assert without_message(after) == without_message(before)


def test_hint_shows_equity_and_recommendation(tmp_path: Path, monkeypatch) -> None:
    """The hint endpoint stores equity and a recommended action."""
    monkeypatch.setattr(poker, "cpu_decide", fake_cpu_check_call)
    client = make_client(tmp_path)
    client.get("/")
    response = client.post("/hint", follow_redirects=True)
    page = response.get_data(as_text=True)
    state = state_of(client)
    hint = state["hint"]
    assert hint is not None
    assert isinstance(hint["equity"], int)
    assert 0 <= hint["equity"] <= 100
    assert hint["action"] in ("fold", "call", "raise")
    assert hint["text"] == [
        t("spec.message.m014", percent=hint["equity"]),
        t("spec.message.m015", action=poker.action_label(hint["action"])),
    ]
    assert esc(hint["text"][0]) in page
    assert esc(hint["text"][1]) in page
    assert state["message"] == t("spec.message.m001")
    client.post("/action", data={"action": "check"})
    rejected = state_of(client)
    assert rejected["message"] == t("spec.message.m008")
    assert rejected["hint"] == hint
    client.post("/action", data={"action": "call"})
    after = state_of(client)
    assert after["hint"] is None
    assert after["message"] == t("spec.message.m001")


def test_hint_recommendation_rules(monkeypatch) -> None:
    """The hint compares equity with the pot odds to pick an action."""
    calls: list[int] = []
    value = {"equity": 0.5}

    def fake_equity(state: dict, player: int, rolls: int) -> float:
        calls.append(rolls)
        return value["equity"]

    monkeypatch.setattr(poker, "monte_carlo_equity", fake_equity)
    state = poker.new_game_state("normal")
    state.update(
        {
            "phase": "flop",
            "board": ["2C", "3D", "7H"],
            "holes": [["AS", "AD"], ["KH", "KD"]],
            "pot": 200,
            "street_bets": [0, 0],
            "stacks": [1400, 1400],
            "button": 0,
        }
    )
    hint = poker.compute_hint(state)
    assert hint["action"] == "check"
    assert hint["equity"] == 50
    assert calls[-1] == 150
    assert hint["text"][0] == t("spec.message.m014", percent=50)
    assert hint["text"][1] == t("spec.message.m015", action=t("action.check"))
    value["equity"] = 0.6
    assert poker.compute_hint(state)["action"] == "bet"
    state["street_bets"] = [0, 50]
    value["equity"] = 0.1
    assert poker.compute_hint(state)["action"] == "fold"
    value["equity"] = 0.8
    hint = poker.compute_hint(state)
    assert hint["action"] == "raise"
    assert hint["text"][1] == t("spec.message.m015", action=t("action.raise"))
    value["equity"] = 0.5
    assert poker.compute_hint(state)["action"] == "call"


def test_cpu_uses_difficulty_rolls_and_thresholds(monkeypatch) -> None:
    """Each difficulty uses its own roll count and decision thresholds."""
    seen: dict[str, int] = {}
    value = {"equity": 0.5}

    def fake_equity(state: dict, player: int, rolls: int) -> float:
        seen["rolls"] = rolls
        return value["equity"]

    monkeypatch.setattr(poker, "monte_carlo_equity", fake_equity)
    monkeypatch.setattr(poker.random, "uniform", lambda low, high: 0.0)
    monkeypatch.setattr(poker.random, "random", lambda: 1.0)
    state = poker.new_game_state("normal")
    state.update(
        {
            "phase": "preflop",
            "board": [],
            "holes": [["AS", "AD"], ["KH", "KD"]],
            "pot": 300,
            "street_bets": [200, 100],
            "committed": [200, 100],
            "stacks": [1300, 1400],
            "button": 0,
            "last_raise_size": 100,
        }
    )
    for difficulty, rolls in (("easy", 60), ("normal", 150), ("hard", 300)):
        state["difficulty"] = difficulty
        poker.cpu_decide(state)
        assert seen["rolls"] == rolls
    state["difficulty"] = "easy"
    value["equity"] = 0.1
    assert poker.cpu_decide(state)[0] == "fold"
    value["equity"] = 0.5
    assert poker.cpu_decide(state)[0] == "call"
    value["equity"] = 0.8
    action, amount = poker.cpu_decide(state)
    assert action == "raise"
    assert amount == 350
    state["difficulty"] = "normal"
    value["equity"] = 0.22
    assert poker.cpu_decide(state)[0] == "fold"
    state["difficulty"] = "hard"
    value["equity"] = 0.27
    assert poker.cpu_decide(state)[0] == "fold"
    value["equity"] = 0.62
    assert poker.cpu_decide(state)[0] == "raise"
    state["difficulty"] = "normal"
    state["street_bets"] = [100, 100]
    state["pot"] = 200
    value["equity"] = 0.5
    assert poker.cpu_decide(state)[0] == "check"
    value["equity"] = 0.7
    action, amount = poker.cpu_decide(state)
    assert action == "raise"
    assert amount == 200


def test_rules_page_lists_all_hands(tmp_path: Path) -> None:
    """The rules page lists all ten hands and the betting basics."""
    client = make_client(tmp_path)
    response = client.get("/rules")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    expected = [
        t("rules.title"),
        t("rules.intro"),
        t("rules.hand_1_name"),
        t("rules.hand_2_name"),
        t("rules.hand_3_name"),
        t("rules.hand_4_name"),
        t("rules.hand_5_name"),
        t("rules.hand_6_name"),
        t("rules.hand_7_name"),
        t("rules.hand_8_name"),
        t("rules.hand_9_name"),
        t("rules.hand_10_name"),
        t("rules.hand_1_desc"),
        t("rules.hand_2_desc"),
        t("rules.hand_3_desc"),
        t("rules.hand_4_desc"),
        t("rules.hand_5_desc"),
        t("rules.hand_6_desc"),
        t("rules.hand_7_desc"),
        t("rules.hand_8_desc"),
        t("rules.hand_9_desc"),
        t("rules.hand_10_desc"),
        t("rules.betting_1"),
        t("rules.betting_2"),
        t("rules.betting_3"),
        t("rules.betting_4"),
        t("rules.betting_5"),
    ]
    for text in expected:
        assert esc(text) in page


def test_new_game_difficulty_and_reset(tmp_path: Path) -> None:
    """A new game resets the match and applies the requested difficulty."""
    client = make_client(tmp_path)
    client.get("/")
    client.post("/action", data={"action": "fold"})
    client.post("/new", data={"difficulty": "hard"})
    state = state_of(client)
    assert state["difficulty"] == "hard"
    assert state["hand_no"] == 1
    assert state["button"] == 0
    assert state["actor"] == 0
    assert state["stacks"] == [1450, 1400]
    assert state["pot"] == 150
    assert state["message"] == t("spec.message.m001")
    assert t("spec.message.m013") in state["log"]
    assert t("spec.message.m012") in state["log"]
    assert state["match_over"] is False
    assert state["result"] is None
    client.post("/new", data={"difficulty": "impossible"})
    assert state_of(client)["difficulty"] == "normal"


def test_state_persists_across_app_instances(tmp_path: Path, monkeypatch) -> None:
    """The stored game resumes after the application is recreated."""
    monkeypatch.setattr(poker, "cpu_decide", fake_cpu_check_call)
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    client.get("/")
    client.post("/action", data={"action": "call"})
    before = state_of(client)
    second = create_app(db_path).test_client()
    after = state_of(second)
    assert after == before
    assert after["phase"] == "flop"
    assert after["hand_no"] == 1


def test_api_state_contract(tmp_path: Path) -> None:
    """The JSON API exposes the documented fields and hides the CPU cards."""
    client = make_client(tmp_path)
    client.get("/")
    state = state_of(client)
    required = [
        "stacks",
        "pot",
        "board",
        "holes",
        "hand_no",
        "button",
        "difficulty",
        "phase",
        "actor",
        "to_call",
        "legal_actions",
        "min_raise_to",
        "max_raise_to",
        "street_bets",
        "hand_over",
        "match_over",
        "winner",
        "showdown",
        "message",
        "log",
        "hint",
        "result",
    ]
    for key in required:
        assert key in state
    assert len(state["holes"][0]) == 2
    assert state["holes"][1] == ["??", "??"]
    assert state["hand_over"] is False
    assert state["result"] is None
    assert state["hint"] is None
    assert state["winner"] is None
    assert state["legal_actions"] == ["fold", "call", "raise", "allin"]
    client.post("/action", data={"action": "fold"})
    folded = state_of(client)
    assert folded["hand_over"] is True
    assert len(folded["holes"][1]) == 2
    assert folded["holes"][1] != ["??", "??"]
    assert folded["legal_actions"] == []
    assert folded["showdown"] is False
    assert folded["result"] == {"winner": 1, "amount": 150}


def test_match_over_blocks_further_actions(tmp_path: Path) -> None:
    """After the match ends only a new game is accepted."""
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    state = poker.new_game_state("normal")
    state.update(
        {
            "button": 0,
            "hand_no": 1,
            "phase": "payout",
            "stacks": [0, 3000],
            "pot": 0,
            "board": ["2C", "3D", "7H", "8S", "9C"],
            "holes": [["KH", "KD"], ["AS", "AD"]],
            "deck": [],
            "actor": 0,
            "pending": [],
            "committed": [1500, 1500],
            "street_bets": [0, 0],
            "hand_over": True,
            "match_over": True,
            "winner": 1,
            "showdown": True,
            "result": {"winner": 1, "amount": 3000},
            "message": t("spec.message.m010"),
            "log": [t("spec.message.m016"), t("spec.message.m010")],
        }
    )
    write_state(db_path, state)
    page = client.get("/").get_data(as_text=True)
    assert esc(t("spec.message.m010")) in page
    assert esc(t("spec.message.m017")) in page
    before = state_of(client)
    assert before["match_over"] is True
    for path, data in (("/action", {"action": "fold"}), ("/next", {}), ("/hint", {})):
        response = client.post(path, data=data, follow_redirects=True)
        assert response.status_code == 200
        after = state_of(client)
        assert after["message"] == t("spec.message.m008")
        assert without_message(after) == without_message(before)
    client.post("/new", data={"difficulty": "normal"})
    fresh = state_of(client)
    assert fresh["match_over"] is False
    assert fresh["stacks"] == [1450, 1400]
    assert fresh["hand_no"] == 1
    assert fresh["button"] == 0
    assert fresh["message"] == t("spec.message.m001")
    assert fresh["winner"] is None


def test_player_all_in_is_called(tmp_path: Path, monkeypatch) -> None:
    """An all-in forces the CPU to fold or call and ends the hand."""
    monkeypatch.setattr(poker, "cpu_decide", lambda state: ("call", None))
    client = make_client(tmp_path)
    client.get("/")
    client.post("/action", data={"action": "allin"})
    state = state_of(client)
    assert state["hand_over"] is True
    assert state["showdown"] is True
    assert state["pot"] == 0
    assert sum(state["stacks"]) == 3000
    assert state["result"]["amount"] == 3000
    if state["result"]["winner"] == "split":
        assert state["stacks"] == [1500, 1500]
        assert state["match_over"] is False
    else:
        assert state["match_over"] is True
        assert state["winner"] == state["result"]["winner"]


def test_routes_reject_when_not_players_turn(tmp_path: Path) -> None:
    """Actions, hints and next hand are rejected when the player cannot act."""
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    state = poker.new_game_state("normal")
    poker.start_hand(state, first=True)
    state["actor"] = 1
    state["pending"] = [1]
    write_state(db_path, state)
    before = state_of(client)
    for path, data in (("/action", {"action": "fold"}), ("/hint", {}), ("/next", {})):
        client.post(path, data=data)
        after = state_of(client)
        assert after["message"] == t("spec.message.m008")
        assert without_message(after) == without_message(before)


def test_invalid_actions_keep_state(tmp_path: Path) -> None:
    """Invalid actions only replace the message."""
    client = make_client(tmp_path)
    client.get("/")
    before = state_of(client)
    cases = [
        ({"action": "check"}, t("spec.message.m008")),
        ({"action": "sample"}, t("spec.message.m008")),
        ({"action": "raise", "amount": "150"}, t("spec.message.m018")),
        ({"action": "raise", "amount": "sample"}, t("spec.message.m018")),
        ({"action": "raise", "amount": "99999"}, t("spec.message.m019")),
        ({"action": "raise", "amount": "100"}, t("spec.message.m018")),
    ]
    for data, expected in cases:
        client.post("/action", data=data)
        after = state_of(client)
        assert after["message"] == expected
        assert without_message(after) == without_message(before)
