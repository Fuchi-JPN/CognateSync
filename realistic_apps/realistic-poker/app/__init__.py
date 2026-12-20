"""Heads-up Texas Hold'em poker game against a CPU opponent."""

from __future__ import annotations

import itertools
import json
import os
import random
import sqlite3
from typing import Any

from flask import Flask, jsonify, redirect, render_template, request

from app.i18n import t

PLAYER = 0
CPU = 1
STARTING_STACK = 1500
SMALL_BLIND = 50
BIG_BLIND = 100
RANKS = "23456789TJQKA"
SUITS = "SHDC"
FULL_DECK = [rank + suit for rank in RANKS for suit in SUITS]
RANK_VALUE = {rank: index + 2 for index, rank in enumerate(RANKS)}
SUIT_INDEX = {suit: index for index, suit in enumerate(SUITS)}
CARD_PAIRS = {card: (RANK_VALUE[card[0]], SUIT_INDEX[card[1]]) for card in FULL_DECK}
SUIT_SYMBOLS = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}
RANK_LABELS = {"T": "10"}
FIVE_INDEX_COMBOS = tuple(itertools.combinations(range(7), 5))
HINT_ROLLS = 150
ACTIONS = ("fold", "check", "call", "raise", "allin")
ERROR_INVALID = "invalid"
ERROR_RAISE = "raise"
ERROR_CHIPS = "chips"
DIFFICULTY_SETTINGS: dict[str, dict[str, float]] = {
    "easy": {
        "rolls": 60,
        "noise": 0.10,
        "fold_factor": 0.8,
        "raise_threshold": 0.75,
        "bluff": 0.15,
    },
    "normal": {
        "rolls": 150,
        "noise": 0.05,
        "fold_factor": 1.0,
        "raise_threshold": 0.65,
        "bluff": 0.08,
    },
    "hard": {
        "rolls": 300,
        "noise": 0.0,
        "fold_factor": 1.1,
        "raise_threshold": 0.60,
        "bluff": 0.04,
    },
}
State = dict[str, Any]


def new_deck() -> list[str]:
    """Return a fresh ordered deck of 52 cards."""
    return list(FULL_DECK)


def new_game_state(difficulty: str) -> State:
    """Return a fresh game state with the standard starting stacks."""
    return {
        "stacks": [STARTING_STACK, STARTING_STACK],
        "button": CPU,
        "hand_no": 0,
        "difficulty": difficulty,
        "phase": "preflop",
        "board": [],
        "holes": [[], []],
        "deck": [],
        "pot": 0,
        "street_bets": [0, 0],
        "committed": [0, 0],
        "actor": PLAYER,
        "pending": [],
        "last_raise_size": BIG_BLIND,
        "hand_over": False,
        "match_over": False,
        "winner": None,
        "showdown": False,
        "folded": [False, False],
        "all_in": [False, False],
        "log": [],
        "message": "",
        "hint": None,
        "result": None,
    }


def card_pairs(cards: list[str]) -> list[tuple[int, int]]:
    """Convert card codes such as AS into evaluator (rank, suit) pairs."""
    return [CARD_PAIRS[card] for card in cards]


def score_five(cards: tuple[tuple[int, int], ...] | list[tuple[int, int]]) -> tuple[int, ...]:
    """Return the comparison tuple for a five-card hand of (rank, suit) pairs."""
    ranks = sorted((card[0] for card in cards), reverse=True)
    flush = cards[0][1] == cards[1][1] == cards[2][1] == cards[3][1] == cards[4][1]
    counts: dict[int, int] = {}
    for rank in ranks:
        counts[rank] = counts.get(rank, 0) + 1
    groups = len(counts)
    if groups == 5:
        straight_high = 0
        if ranks[0] - ranks[4] == 4:
            straight_high = ranks[0]
        elif ranks[0] == 14 and ranks[1] == 5:
            straight_high = 5
        if straight_high:
            if flush:
                return (8, straight_high)
            return (4, straight_high)
        if flush:
            return (5, ranks[0], ranks[1], ranks[2], ranks[3], ranks[4])
        return (0, ranks[0], ranks[1], ranks[2], ranks[3], ranks[4])
    ordered = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)
    if groups == 2:
        if ordered[0][1] == 4:
            return (7, ordered[0][0], ordered[1][0])
        return (6, ordered[0][0], ordered[1][0])
    if groups == 3:
        if ordered[0][1] == 3:
            return (3, ordered[0][0], ordered[1][0], ordered[2][0])
        return (2, ordered[0][0], ordered[1][0], ordered[2][0])
    return (1, ordered[0][0], ordered[1][0], ordered[2][0], ordered[3][0])


def best_seven(cards: list[tuple[int, int]]) -> tuple[tuple[int, ...], list[tuple[int, int]]]:
    """Return the best score and the best five cards out of seven."""
    best: tuple[int, ...] | None = None
    best_cards: list[tuple[int, int]] = []
    for combo in FIVE_INDEX_COMBOS:
        picked = [cards[combo[0]], cards[combo[1]], cards[combo[2]], cards[combo[3]], cards[combo[4]]]
        score = score_five(picked)
        if best is None or score > best:
            best = score
            best_cards = picked
    return best if best is not None else (0,), best_cards


def best_score(cards: list[tuple[int, int]]) -> tuple[int, ...]:
    """Return only the best score out of seven cards."""
    best: tuple[int, ...] | None = None
    for combo in FIVE_INDEX_COMBOS:
        score = score_five(
            (cards[combo[0]], cards[combo[1]], cards[combo[2]], cards[combo[3]], cards[combo[4]])
        )
        if best is None or score > best:
            best = score
    return best if best is not None else (0,)


def hand_name(score: tuple[int, ...]) -> str:
    """Return the translated hand category name for a score."""
    category = score[0]
    if category == 8:
        if score[1] == 14:
            return t("hand.royal_flush")
        return t("hand.straight_flush")
    if category == 7:
        return t("hand.four_of_a_kind")
    if category == 6:
        return t("hand.full_house")
    if category == 5:
        return t("hand.flush")
    if category == 4:
        return t("hand.straight")
    if category == 3:
        return t("hand.three_of_a_kind")
    if category == 2:
        return t("hand.two_pair")
    if category == 1:
        return t("hand.one_pair")
    return t("hand.high_card")


def card_label(card: str) -> str:
    """Return the display label of a card such as A♠."""
    return RANK_LABELS.get(card[0], card[0]) + SUIT_SYMBOLS[card[1]]


def cards_text(cards: list[str]) -> str:
    """Return the display labels of several cards separated by spaces."""
    return " ".join(card_label(card) for card in cards)


def card_views(cards: list[str], hidden: bool = False) -> list[dict[str, Any]]:
    """Return template display data for cards, optionally hidden as card backs."""
    views: list[dict[str, Any]] = []
    for card in cards:
        if hidden:
            views.append({"label": t("card.hidden"), "red": False, "hidden": True})
        else:
            views.append({"label": card_label(card), "red": card[1] in "HD", "hidden": False})
    return views


def phase_label(phase: str) -> str:
    """Return the translated name of a phase."""
    if phase == "preflop":
        return t("phase.preflop")
    if phase == "flop":
        return t("phase.flop")
    if phase == "turn":
        return t("phase.turn")
    if phase == "river":
        return t("phase.river")
    if phase == "showdown":
        return t("phase.showdown")
    return t("phase.payout")


def action_label(action: str) -> str:
    """Return the translated name of an action."""
    if action == "fold":
        return t("action.fold")
    if action == "check":
        return t("action.check")
    if action == "call":
        return t("action.call")
    if action == "bet":
        return t("action.bet")
    if action == "raise":
        return t("action.raise")
    return t("action.allin")


def to_call_amount(state: State, player: int) -> int:
    """Return the chips the player must put in to match the highest street bet."""
    return max(state["street_bets"]) - state["street_bets"][player]


def can_act(state: State, player: int) -> bool:
    """Return True when the player still has chips and is not folded or all-in."""
    return (
        state["stacks"][player] > 0
        and not state["all_in"][player]
        and not state["folded"][player]
    )


def monte_carlo_equity(state: State, player: int, rolls: int) -> float:
    """Estimate win equity by sampling unknown cards from the full deck."""
    known = set(state["holes"][player]) | set(state["board"])
    unseen = [CARD_PAIRS[card] for card in FULL_DECK if card not in known]
    board = card_pairs(state["board"])
    holes = card_pairs(state["holes"][player])
    draws = 2 + (5 - len(board))
    wins = 0.0
    for _ in range(rolls):
        sample = random.sample(unseen, draws)
        full_board = board + sample[2:]
        hero = best_score(holes + full_board)
        villain = best_score(sample[:2] + full_board)
        if hero > villain:
            wins += 1.0
        elif hero == villain:
            wins += 0.5
    return wins / rolls


def _round_to_ten(value: float) -> int:
    """Round a chip amount to the nearest multiple of ten."""
    return int(round(value / 10.0)) * 10


def _pay(state: State, player: int, amount: int) -> None:
    """Move chips from a stack into the pot."""
    state["stacks"][player] -= amount
    state["street_bets"][player] += amount
    state["committed"][player] += amount
    state["pot"] += amount
    if state["stacks"][player] <= 0:
        state["all_in"][player] = True


def check_match_over(state: State) -> None:
    """Mark the match as over when one of the stacks is empty."""
    if state["stacks"][PLAYER] <= 0 and state["stacks"][CPU] <= 0:
        state["match_over"] = True
        state["winner"] = None
    elif state["stacks"][PLAYER] <= 0:
        state["match_over"] = True
        state["winner"] = CPU
    elif state["stacks"][CPU] <= 0:
        state["match_over"] = True
        state["winner"] = PLAYER


def finish_fold(state: State, folder: int) -> None:
    """Award the pot to the opponent of the folding player and end the hand."""
    winner = 1 - folder
    amount = state["pot"]
    state["stacks"][winner] += amount
    state["pot"] = 0
    state["phase"] = "payout"
    state["showdown"] = False
    state["hand_over"] = True
    state["pending"] = []
    state["result"] = {"winner": winner, "amount": amount}
    if winner == PLAYER:
        state["message"] = t("spec.message.m009")
    else:
        state["message"] = t("spec.message.m010")
    state["log"].append(state["message"])
    check_match_over(state)


def showdown(state: State) -> None:
    """Refund unmatched chips, compare the hands, and pay out the pot."""
    committed = state["committed"]
    if committed[PLAYER] != committed[CPU]:
        high = PLAYER if committed[PLAYER] > committed[CPU] else CPU
        low = 1 - high
        excess = committed[high] - committed[low]
        state["stacks"][high] += excess
        state["pot"] -= excess
        committed[high] = committed[low]
    state["phase"] = "showdown"
    state["showdown"] = True
    player_score, _ = best_seven(card_pairs(state["holes"][PLAYER] + state["board"]))
    cpu_score, _ = best_seven(card_pairs(state["holes"][CPU] + state["board"]))
    state["log"].append(t("spec.message.m016"))
    state["log"].append(
        t(
            "log.showdown",
            player_hand=hand_name(player_score),
            cpu_hand=hand_name(cpu_score),
        )
    )
    pot = state["pot"]
    state["pending"] = []
    if player_score > cpu_score:
        state["stacks"][PLAYER] += pot
        state["result"] = {"winner": PLAYER, "amount": pot}
        state["message"] = t("spec.message.m009")
    elif cpu_score > player_score:
        state["stacks"][CPU] += pot
        state["result"] = {"winner": CPU, "amount": pot}
        state["message"] = t("spec.message.m010")
    else:
        half = pot // 2
        state["stacks"][PLAYER] += half
        state["stacks"][CPU] += half
        if pot % 2:
            state["stacks"][1 - state["button"]] += 1
        state["result"] = {"winner": "split", "amount": pot}
        state["message"] = t("spec.message.m011")
    state["log"].append(state["message"])
    state["pot"] = 0
    state["phase"] = "payout"
    state["hand_over"] = True
    check_match_over(state)


def next_street(state: State) -> None:
    """Reveal the next street and open a new betting round."""
    if state["phase"] == "preflop":
        cards = [state["deck"].pop() for _ in range(3)]
        state["board"].extend(cards)
        state["phase"] = "flop"
        state["log"].append(t("log.flop", cards=cards_text(cards)))
    elif state["phase"] == "flop":
        card = state["deck"].pop()
        state["board"].append(card)
        state["phase"] = "turn"
        state["log"].append(t("log.turn", cards=cards_text([card])))
    elif state["phase"] == "turn":
        card = state["deck"].pop()
        state["board"].append(card)
        state["phase"] = "river"
        state["log"].append(t("log.river", cards=cards_text([card])))
    state["street_bets"] = [0, 0]
    state["last_raise_size"] = BIG_BLIND
    order = [1 - state["button"], state["button"]]
    state["pending"] = [seat for seat in order if can_act(state, seat)]
    state["actor"] = state["pending"][0] if state["pending"] else 1 - state["button"]


def runout(state: State) -> None:
    """Deal the remaining board cards and go to showdown."""
    while len(state["board"]) < 5:
        if not state["board"]:
            cards = [state["deck"].pop() for _ in range(3)]
            state["board"].extend(cards)
            state["phase"] = "flop"
            state["log"].append(t("log.flop", cards=cards_text(cards)))
        else:
            card = state["deck"].pop()
            state["board"].append(card)
            if len(state["board"]) == 4:
                state["phase"] = "turn"
                state["log"].append(t("log.turn", cards=cards_text([card])))
            else:
                state["phase"] = "river"
                state["log"].append(t("log.river", cards=cards_text([card])))
    showdown(state)


def progress(state: State) -> None:
    """Advance the hand until someone must act or the hand is over."""
    if state["hand_over"]:
        return
    if state["all_in"][PLAYER] or state["all_in"][CPU]:
        able = [seat for seat in (PLAYER, CPU) if can_act(state, seat)]
        if not able:
            runout(state)
            return
        seat = able[0]
        if to_call_amount(state, seat) <= 0:
            runout(state)
            return
        if seat not in state["pending"]:
            state["pending"].append(seat)
        state["actor"] = seat
        return
    if state["pending"]:
        state["actor"] = state["pending"][0]
        return
    if state["phase"] == "river":
        runout(state)
        return
    next_street(state)


def apply_action(state: State, player: int, action: str, amount: int | None = None) -> None:
    """Apply a legal action for the given player and advance the hand."""
    old_max = max(state["street_bets"])
    street_before = state["street_bets"][player]
    to_call = old_max - street_before
    if action == "fold":
        state["folded"][player] = True
        if player == PLAYER:
            state["log"].append(t("spec.message.m002"))
        else:
            state["log"].append(t("log.cpu_fold"))
        state["pending"] = [seat for seat in state["pending"] if seat != player]
        finish_fold(state, player)
        return
    if action == "check":
        if player == PLAYER:
            state["log"].append(t("spec.message.m003"))
        else:
            state["log"].append(t("log.cpu_check"))
    elif action == "call":
        paid = min(to_call, state["stacks"][player])
        _pay(state, player, paid)
        if player == PLAYER:
            state["log"].append(t("spec.message.m004"))
        else:
            state["log"].append(t("log.cpu_call", amount=paid))
    elif action == "raise":
        new_bet = int(amount) if amount is not None else 0
        paid = new_bet - street_before
        _pay(state, player, paid)
        state["last_raise_size"] = new_bet - old_max
        if player == PLAYER:
            if old_max == 0:
                state["log"].append(t("spec.message.m005"))
            else:
                state["log"].append(t("spec.message.m006"))
        else:
            if old_max == 0:
                state["log"].append(t("log.cpu_bet", amount=new_bet))
            else:
                state["log"].append(t("log.cpu_raise", amount=new_bet))
    else:
        paid = state["stacks"][player]
        new_bet = street_before + paid
        _pay(state, player, paid)
        if new_bet > old_max:
            state["last_raise_size"] = new_bet - old_max
        if player == PLAYER:
            state["log"].append(t("spec.message.m007"))
        else:
            state["log"].append(t("log.cpu_allin", amount=new_bet))
    state["pending"] = [seat for seat in state["pending"] if seat != player]
    new_max = max(state["street_bets"])
    if new_max > old_max:
        opponent = 1 - player
        if can_act(state, opponent) and opponent not in state["pending"]:
            state["pending"].append(opponent)
    progress(state)


def cpu_decide(state: State) -> tuple[str, int | None]:
    """Choose the CPU action from its estimated equity and the pot odds."""
    settings = DIFFICULTY_SETTINGS[state["difficulty"]]
    to_call = to_call_amount(state, CPU)
    pot = state["pot"]
    pot_odds = to_call / (pot + to_call) if pot + to_call > 0 else 0.0
    equity = monte_carlo_equity(state, CPU, int(settings["rolls"]))
    noise = settings["noise"]
    if noise:
        equity += random.uniform(-noise, noise)
    equity = min(1.0, max(0.0, equity))
    fold_threshold = pot_odds * settings["fold_factor"]
    raise_threshold = settings["raise_threshold"]
    street_bets = state["street_bets"]
    max_bet = max(street_bets)
    max_to = street_bets[CPU] + state["stacks"][CPU]
    raise_size = max(state["last_raise_size"], _round_to_ten(pot * 0.5))
    if to_call <= 0:
        if equity > raise_threshold or random.random() < settings["bluff"]:
            target = max_bet + raise_size
            if target >= max_to:
                return "allin", max_to
            return "raise", target
        return "check", None
    if equity < fold_threshold:
        return "fold", None
    if equity > raise_threshold:
        target = max_bet + raise_size
        if target >= max_to:
            return "allin", max_to
        return "raise", target
    return "call", None


def play_cpu_turns(state: State) -> None:
    """Run CPU actions until the player must act or the hand is over."""
    while not state["hand_over"] and state["actor"] == CPU:
        action, amount = cpu_decide(state)
        apply_action(state, CPU, action, amount)


def compute_hint(state: State) -> dict[str, Any]:
    """Estimate the player's equity and recommend an action."""
    to_call = to_call_amount(state, PLAYER)
    equity = monte_carlo_equity(state, PLAYER, HINT_ROLLS)
    pot_odds = to_call / (state["pot"] + to_call) if state["pot"] + to_call > 0 else 0.0
    if to_call <= 0:
        action = "check" if equity < 0.55 else "bet"
    elif equity < pot_odds:
        action = "fold"
    elif equity > 0.7:
        action = "raise"
    else:
        action = "call"
    percent = round(equity * 100)
    return {
        "equity": percent,
        "action": action,
        "action_label": action_label(action),
        "text": [
            t("spec.message.m014", percent=percent),
            t("spec.message.m015", action=action_label(action)),
        ],
    }


def _parse_amount(raw_amount: str | None) -> int | None:
    """Parse a raise amount from form data."""
    if raw_amount is None:
        return None
    text = str(raw_amount).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def validate_player_action(
    state: State, action: str, raw_amount: str | None
) -> tuple[bool, int | None, str | None]:
    """Validate a player action; return (ok, raise amount, error code)."""
    if state["hand_over"] or state["match_over"] or state["actor"] != PLAYER:
        return False, None, ERROR_INVALID
    if action not in ACTIONS:
        return False, None, ERROR_INVALID
    to_call = to_call_amount(state, PLAYER)
    if action == "fold":
        return True, None, None
    if action == "check":
        if to_call != 0:
            return False, None, ERROR_INVALID
        return True, None, None
    if action == "call":
        if to_call <= 0:
            return False, None, ERROR_INVALID
        return True, None, None
    if action == "allin":
        if state["stacks"][PLAYER] <= 0:
            return False, None, ERROR_CHIPS
        return True, None, None
    amount = _parse_amount(raw_amount)
    if amount is None:
        return False, None, ERROR_RAISE
    max_bet = max(state["street_bets"])
    max_to = state["street_bets"][PLAYER] + state["stacks"][PLAYER]
    if amount <= max_bet:
        return False, None, ERROR_RAISE
    if amount > max_to:
        return False, None, ERROR_CHIPS
    min_to = max_bet + state["last_raise_size"]
    if amount < min_to and amount != max_to:
        return False, None, ERROR_RAISE
    return True, amount, None


def error_message(code: str | None) -> str:
    """Return the translated message for a validation error code."""
    if code == ERROR_RAISE:
        return t("spec.message.m018")
    if code == ERROR_CHIPS:
        return t("spec.message.m019")
    return t("spec.message.m008")


def legal_actions(state: State) -> list[str]:
    """Return the actions the player may legally take now."""
    if state["hand_over"] or state["match_over"] or state["actor"] != PLAYER:
        return []
    to_call = to_call_amount(state, PLAYER)
    stack = state["stacks"][PLAYER]
    max_bet = max(state["street_bets"])
    min_raise_to = max_bet + state["last_raise_size"]
    actions = ["fold"]
    if to_call == 0:
        actions.append("check")
    else:
        actions.append("call")
    if stack > to_call and min_raise_to <= state["street_bets"][PLAYER] + stack:
        actions.append("raise")
    if stack > 0:
        actions.append("allin")
    return actions


def sync_message(state: State) -> None:
    """Set the status message for the next player decision."""
    if state["hand_over"]:
        return
    state["message"] = t("spec.message.m001")


def start_hand(state: State, first: bool = False) -> None:
    """Start a hand, post blinds, deal cards, and let the CPU act if needed."""
    state["button"] = PLAYER if first else 1 - state["button"]
    state["hand_no"] += 1
    state["deck"] = new_deck()
    random.shuffle(state["deck"])
    state["holes"] = [[], []]
    for _ in range(2):
        state["holes"][PLAYER].append(state["deck"].pop())
        state["holes"][CPU].append(state["deck"].pop())
    state["board"] = []
    state["pot"] = 0
    state["street_bets"] = [0, 0]
    state["committed"] = [0, 0]
    state["folded"] = [False, False]
    state["all_in"] = [False, False]
    state["last_raise_size"] = BIG_BLIND
    state["phase"] = "preflop"
    state["hand_over"] = False
    state["match_over"] = False
    state["winner"] = None
    state["showdown"] = False
    state["result"] = None
    state["hint"] = None
    state["message"] = ""
    state["pending"] = []
    state["actor"] = state["button"]
    if first:
        state["log"] = [t("spec.message.m013"), t("spec.message.m012")]
    else:
        state["log"] = [t("spec.message.m012")]
    small_blind_seat = state["button"]
    big_blind_seat = 1 - state["button"]
    _pay(state, small_blind_seat, min(SMALL_BLIND, state["stacks"][small_blind_seat]))
    _pay(state, big_blind_seat, min(BIG_BLIND, state["stacks"][big_blind_seat]))
    order = [small_blind_seat, big_blind_seat]
    state["pending"] = [seat for seat in order if can_act(state, seat)]
    state["actor"] = state["pending"][0] if state["pending"] else small_blind_seat
    progress(state)
    if not state["hand_over"] and state["actor"] == CPU:
        play_cpu_turns(state)
    sync_message(state)


def api_payload(state: State) -> dict[str, Any]:
    """Build the JSON payload for the current state."""
    reveal_cpu = state["showdown"] or state["hand_over"]
    cpu_holes = state["holes"][CPU] if reveal_cpu else ["??", "??"]
    max_bet = max(state["street_bets"])
    return {
        "stacks": state["stacks"],
        "pot": state["pot"],
        "board": state["board"],
        "holes": [state["holes"][PLAYER], cpu_holes],
        "hand_no": state["hand_no"],
        "button": state["button"],
        "difficulty": state["difficulty"],
        "phase": state["phase"],
        "actor": state["actor"],
        "to_call": 0 if state["hand_over"] else to_call_amount(state, PLAYER),
        "legal_actions": legal_actions(state),
        "min_raise_to": max_bet + state["last_raise_size"],
        "max_raise_to": state["street_bets"][PLAYER] + state["stacks"][PLAYER],
        "street_bets": state["street_bets"],
        "hand_over": state["hand_over"],
        "match_over": state["match_over"],
        "winner": state["winner"],
        "showdown": state["showdown"],
        "message": state["message"],
        "log": state["log"],
        "hint": state["hint"],
        "result": state["result"],
        "pending": state["pending"],
        "last_raise_size": state["last_raise_size"],
        "committed": state["committed"],
        "folded": state["folded"],
        "all_in": state["all_in"],
    }


def init_db(path: str) -> None:
    """Create the games table and the first game when the database is empty."""
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS games (id INTEGER PRIMARY KEY, state TEXT NOT NULL)"
        )
        row = conn.execute("SELECT id FROM games WHERE id = 1").fetchone()
        if row is None:
            state = new_game_state("normal")
            start_hand(state, first=True)
            conn.execute(
                "INSERT INTO games (id, state) VALUES (1, ?)", (json.dumps(state),)
            )
        conn.commit()
    finally:
        conn.close()


def load_state(conn: sqlite3.Connection) -> State:
    """Load the single stored game state."""
    row = conn.execute("SELECT state FROM games WHERE id = 1").fetchone()
    return json.loads(row[0])


def save_state(conn: sqlite3.Connection, state: State) -> None:
    """Persist the game state and commit."""
    conn.execute("UPDATE games SET state = ? WHERE id = 1", (json.dumps(state),))
    conn.commit()


def create_app(db_path: str | None = None) -> Flask:
    """Create the poker application."""
    if db_path is None:
        db_path = os.environ.get("APP_DB", "app.db")
    init_db(db_path)
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t

    def connect() -> sqlite3.Connection:
        """Open a connection to the game database."""
        return sqlite3.connect(db_path)

    def index_context(state: State) -> dict[str, Any]:
        """Build the template variables for the game page."""
        reveal_cpu = state["showdown"] or state["hand_over"]
        max_bet = max(state["street_bets"])
        return {
            "stacks_player": state["stacks"][PLAYER],
            "stacks_cpu": state["stacks"][CPU],
            "pot": state["pot"],
            "phase_label": phase_label(state["phase"]),
            "hand_no": state["hand_no"],
            "button_label": t("label.player") if state["button"] == PLAYER else t("label.cpu"),
            "to_call": 0 if state["hand_over"] else to_call_amount(state, PLAYER),
            "street_bets": state["street_bets"],
            "board_cards": card_views(state["board"]),
            "player_cards": card_views(state["holes"][PLAYER]),
            "cpu_cards": card_views(state["holes"][CPU], hidden=not reveal_cpu),
            "message": state["message"],
            "hint": state["hint"],
            "log": state["log"],
            "difficulty": state["difficulty"],
            "legal_actions": legal_actions(state),
            "min_raise_to": max_bet + state["last_raise_size"],
            "max_raise_to": state["street_bets"][PLAYER] + state["stacks"][PLAYER],
            "hand_over": state["hand_over"],
            "match_over": state["match_over"],
            "showdown": state["showdown"],
            "winner": state["winner"],
            "can_act": (
                state["actor"] == PLAYER
                and not state["hand_over"]
                and not state["match_over"]
            ),
            "result": state["result"],
        }

    @app.get("/")
    def index() -> str:
        """Render the current game."""
        conn = connect()
        try:
            state = load_state(conn)
        finally:
            conn.close()
        return render_template("index.html", **index_context(state))

    @app.post("/new")
    def new_game():
        """Start a new game with the requested difficulty."""
        difficulty = request.form.get("difficulty", "normal")
        if difficulty not in DIFFICULTY_SETTINGS:
            difficulty = "normal"
        state = new_game_state(difficulty)
        start_hand(state, first=True)
        conn = connect()
        try:
            save_state(conn, state)
        finally:
            conn.close()
        return redirect("/")

    @app.post("/action")
    def action():
        """Apply a player action and let the CPU respond."""
        conn = connect()
        try:
            state = load_state(conn)
            name = request.form.get("action", "")
            ok, amount, error = validate_player_action(
                state, name, request.form.get("amount")
            )
            if not ok:
                state["message"] = error_message(error)
                save_state(conn, state)
                return redirect("/")
            state["hint"] = None
            apply_action(state, PLAYER, name, amount)
            if not state["hand_over"] and state["actor"] == CPU:
                play_cpu_turns(state)
            sync_message(state)
            save_state(conn, state)
        finally:
            conn.close()
        return redirect("/")

    @app.post("/next")
    def next_hand():
        """Start the next hand after the current hand has finished."""
        conn = connect()
        try:
            state = load_state(conn)
            if not state["hand_over"] or state["match_over"]:
                state["message"] = t("spec.message.m008")
                save_state(conn, state)
                return redirect("/")
            start_hand(state)
            save_state(conn, state)
        finally:
            conn.close()
        return redirect("/")

    @app.post("/hint")
    def hint():
        """Compute and store a hint for the player."""
        conn = connect()
        try:
            state = load_state(conn)
            if state["hand_over"] or state["match_over"] or state["actor"] != PLAYER:
                state["message"] = t("spec.message.m008")
                save_state(conn, state)
                return redirect("/")
            state["hint"] = compute_hint(state)
            save_state(conn, state)
        finally:
            conn.close()
        return redirect("/")

    @app.get("/rules")
    def rules() -> str:
        """Render the hand ranking and betting rules page."""
        hands = [
            {"name": t("rules.hand_1_name"), "desc": t("rules.hand_1_desc")},
            {"name": t("rules.hand_2_name"), "desc": t("rules.hand_2_desc")},
            {"name": t("rules.hand_3_name"), "desc": t("rules.hand_3_desc")},
            {"name": t("rules.hand_4_name"), "desc": t("rules.hand_4_desc")},
            {"name": t("rules.hand_5_name"), "desc": t("rules.hand_5_desc")},
            {"name": t("rules.hand_6_name"), "desc": t("rules.hand_6_desc")},
            {"name": t("rules.hand_7_name"), "desc": t("rules.hand_7_desc")},
            {"name": t("rules.hand_8_name"), "desc": t("rules.hand_8_desc")},
            {"name": t("rules.hand_9_name"), "desc": t("rules.hand_9_desc")},
            {"name": t("rules.hand_10_name"), "desc": t("rules.hand_10_desc")},
        ]
        betting = [
            t("rules.betting_1"),
            t("rules.betting_2"),
            t("rules.betting_3"),
            t("rules.betting_4"),
            t("rules.betting_5"),
        ]
        return render_template("rules.html", hands=hands, betting=betting)

    @app.get("/api/state")
    def api_state():
        """Return the current game state as JSON."""
        conn = connect()
        try:
            state = load_state(conn)
        finally:
            conn.close()
        return jsonify(api_payload(state))

    return app
