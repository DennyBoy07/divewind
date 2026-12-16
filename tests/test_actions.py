"""Tests for the action model and planner-output parsing."""

import pytest

from divewind.actions import Action, ActionType, parse_action, parse_plan


def test_click_parses_with_normalized_coords():
    action = parse_action({"type": "click", "x": 500, "y": 400})
    assert action.type is ActionType.CLICK
    assert (action.x, action.y) == (500, 400)


def test_unknown_type_is_rejected():
    with pytest.raises(ValueError, match="unknown action type"):
        parse_action({"type": "teleport", "x": 1, "y": 1})


def test_click_without_coords_is_rejected():
    with pytest.raises(ValueError, match="needs x and y"):
        parse_action({"type": "click"})


def test_out_of_range_coord_is_rejected():
    with pytest.raises(ValueError, match="must be 0..1000"):
        parse_action({"type": "click", "x": 1500, "y": 10})


def test_drag_needs_end_point():
    with pytest.raises(ValueError, match="needs x2 and y2"):
        parse_action({"type": "drag", "x": 10, "y": 10})


def test_type_needs_text():
    with pytest.raises(ValueError, match="needs non-empty text"):
        parse_action({"type": "type", "text": "   "})


def test_bare_json_array_parses():
    actions = parse_plan('[{"type": "click", "x": 100, "y": 200}, {"type": "done"}]')
    assert [a.type for a in actions] == [ActionType.CLICK, ActionType.DONE]


def test_fenced_json_block_parses():
    actions = parse_plan('```json\n[{"type": "wait", "amount": 500}]\n```')
    assert actions[0].type is ActionType.WAIT
    assert actions[0].amount == 500


def test_object_with_actions_key_parses():
    actions = parse_plan('{"actions": [{"type": "noop"}]}')
    assert actions[0].type is ActionType.NOOP


def test_empty_output_is_rejected():
    with pytest.raises(ValueError, match="empty planner output"):
        parse_plan("   ")


def test_invalid_json_is_rejected():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_plan("click the button please")


def test_empty_array_becomes_noop():
    assert parse_plan("[]")[0].type is ActionType.NOOP


def test_action_round_trips_through_dict():
    action = Action(type=ActionType.DRAG, x=10, y=20, x2=30, y2=40)
    assert parse_action(action.to_dict()) == action
