import os
import urllib.parse

import httpx

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000")

EXISTING_NUMBERS = {
    "1234567890",
    "1234567891",
    "1234567892",
    "1234567893",
    "0012345678",
}


def register(body):
    return httpx.post(f"{BASE_URL}/parcels", json=body)


def track(number):
    return httpx.get(f"{BASE_URL}/parcels/{urllib.parse.quote(number, safe='')}")


def assert_registered(body):
    """The body has a new, valid number and the status "registered"."""
    assert body["status"] == "registered"
    number = body["number"]
    assert isinstance(number, str)
    assert len(number) == 10
    assert number.isascii() and number.isdigit()
    assert len(set(number)) > 1
    assert number not in EXISTING_NUMBERS


def test_tc_01_valid_recipient_and_decimal_weight():
    response = register({"recipient": "Sara", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_02_create_then_track():
    response = register({"recipient": "Sara", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())
    number = response.json()["number"]

    response = track(number)
    assert response.status_code == 200
    assert response.json()["number"] == number
    assert response.json()["status"] == "registered"


def test_tc_03_identical_requests_get_unique_numbers():
    response = register({"recipient": "Sara", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())
    first_number = response.json()["number"]

    response = register({"recipient": "Sara", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())
    second_number = response.json()["number"]

    assert first_number != second_number


def test_tc_04_recipient_1_character():
    response = register({"recipient": "S", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_05_recipient_100_characters():
    response = register({"recipient": "ABCDEFGHIJ" * 10, "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_06_recipient_accent_apostrophe_hyphen():
    response = register({"recipient": "Zo\u00eb O'Neil-N\u00fa\u00f1ez", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_07_recipient_arabic():
    # Sara in Arabic: seen, alef, reh, teh marbuta
    response = register({"recipient": "\u0633\u0627\u0631\u0629", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_08_recipient_emoji():
    response = register({"recipient": "Sara \U0001F600", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_09_recipient_zero_width_space_inside_name():
    response = register({"recipient": "Sa\u200bra", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_10_recipient_spaces_around_name():
    response = register({"recipient": "  Sara  ", "weight": 2.5})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_11_weight_zero():
    response = register({"recipient": "Sara", "weight": 0})
    assert response.status_code == 400


def test_tc_12_weight_just_above_zero():
    response = register({"recipient": "Sara", "weight": 0.001})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_13_weight_just_below_zero():
    response = register({"recipient": "Sara", "weight": -0.001})
    assert response.status_code == 400


def test_tc_15_weight_just_below_30():
    response = register({"recipient": "Sara", "weight": 29.999})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_16_weight_exactly_30():
    response = register({"recipient": "Sara", "weight": 30})
    assert response.status_code == 201
    assert_registered(response.json())


def test_tc_17_weight_just_above_30():
    response = register({"recipient": "Sara", "weight": 30.001})
    assert response.status_code == 400


def test_tc_19_weight_missing():
    response = register({"recipient": "Sara"})
    assert response.status_code == 400


def test_tc_20_weight_text():
    response = register({"recipient": "Sara", "weight": "5"})
    assert response.status_code == 400


def test_tc_21_weight_null():
    response = register({"recipient": "Sara", "weight": None})
    assert response.status_code == 400


def test_tc_22_weight_boolean():
    response = register({"recipient": "Sara", "weight": True})
    assert response.status_code == 400


def test_tc_26_recipient_empty():
    response = register({"recipient": "", "weight": 2.5})
    assert response.status_code == 400


def test_tc_28_recipient_only_spaces():
    response = register({"recipient": "     ", "weight": 2.5})
    assert response.status_code == 400


def test_tc_29_recipient_only_tab_and_line_break():
    response = register({"recipient": "\t\n", "weight": 2.5})
    assert response.status_code == 400


def test_tc_30_recipient_only_non_breaking_space():
    response = register({"recipient": "\u00a0", "weight": 2.5})
    assert response.status_code == 400


def test_tc_31_recipient_only_zero_width_space():
    response = register({"recipient": "\u200b", "weight": 2.5})
    assert response.status_code == 400


def test_tc_32_recipient_101_characters():
    response = register({"recipient": "ABCDEFGHIJ" * 10 + "K", "weight": 2.5})
    assert response.status_code == 400


def test_tc_33_recipient_missing():
    response = register({"weight": 2.5})
    assert response.status_code == 400


def test_tc_34_recipient_null():
    response = register({"recipient": None, "weight": 2.5})
    assert response.status_code == 400


def test_tc_36_recipient_array():
    response = register({"recipient": ["Sara"], "weight": 2.5})
    assert response.status_code == 400
