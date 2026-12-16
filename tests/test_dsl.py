"""Tests for the line-oriented command DSL parser."""

import pytest

from divewind.actions import ActionType
from divewind.dsl import parse_command_line, parse_dsl


def test_click_with_coords():
    action = parse_command_line("click 500,400")
    assert action.type is ActionType.CLICK
    assert (action.x, action.y) == (500, 400)


def test_click_without_coords_defaults_to_center():
    action = parse_command_line("click")
    assert (action.x, action.y) == (500, 500)


def test_move_with_speed():
    action = parse_command_line("move 100,200 fast")
    assert action.type is ActionType.MOVE
    assert (action.x, action.y) == (100, 200)


def test_drag_two_points():
    action = parse_command_line("drag 10,20 300,400")
    assert action.type is ActionType.DRAG
    assert (action.x, action.y, action.x2, action.y2) == (10, 20, 300, 400)


def test_scroll_negative_is_up():
    action = parse_command_line("scroll -300")
    assert action.type is ActionType.SCROLL
    assert action.amount == -300


def test_press_key_lowercased():
    action = parse_command_line("press Enter")
    assert action.type is ActionType.KEY
    assert action.key == "enter"


def test_hotkey():
    action = parse_command_line("hotkey ctrl+l")
    assert action.type is ActionType.HOTKEY
    assert action.key == "ctrl+l"


def test_type_keeps_free_text():
    action = parse_command_line("type Hello, World!")
    assert action.type is ActionType.TYPE
    assert action.text == "Hello, World!"


def test_sleep_alias():
    assert parse_command_line("sleep 500").amount == 500
    assert parse_command_line("sleepMILLISECONDS 250").amount == 250


def test_open_app():
    action = parse_command_line("open_app notepad")
    assert action.type is ActionType.OPEN_APP
    assert action.app == "notepad"


def test_done_and_stop():
    assert parse_command_line("done").type is ActionType.DONE
    assert parse_command_line("stop").type is ActionType.DONE


def test_annotation_verbs_parse():
    action = parse_command_line("box 100,100 200,50")
    assert action.type is ActionType.ANNOTATE
    action = parse_command_line("label 300,400 Search here")
    assert action.type is ActionType.ANNOTATE


def test_blank_and_comment_lines_are_noop():
    assert parse_command_line("").type is ActionType.NOOP
    assert parse_command_line("# a comment").type is ActionType.NOOP


def test_unknown_verb_is_rejected_with_the_line():
    with pytest.raises(ValueError, match="Invalid Skydive command"):
        parse_command_line("teleport 100,100")


def test_bad_coords_are_rejected():
    with pytest.raises(ValueError, match="0..1000"):
        parse_command_line("click 5000,10")


def test_multi_line_program_parses_in_order():
    actions = parse_dsl("move 100,100\nclick 100,100\ntype hello\ndone\n")
    assert [a.type for a in actions] == [
        ActionType.MOVE, ActionType.CLICK, ActionType.TYPE, ActionType.DONE,
    ]


def test_empty_program_is_rejected():
    with pytest.raises(ValueError, match="empty DSL program"):
        parse_dsl("  \n  ")
