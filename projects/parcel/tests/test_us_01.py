import os
import urllib.parse

import httpx

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000")


def get_parcel(number):
    encoded = urllib.parse.quote(number, safe="")
    return httpx.get(f"{BASE_URL}/parcels/{encoded}")


def test_tc_01_registered_parcel():
    number = "1234567890"
    response = get_parcel(number)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["number"], str)
    assert body["number"] == number
    assert body["status"] == "registered"


def test_tc_02_in_transit_parcel():
    number = "1234567891"
    response = get_parcel(number)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["number"], str)
    assert body["number"] == number
    assert body["status"] == "in_transit"


def test_tc_03_delivered_parcel():
    number = "1234567892"
    response = get_parcel(number)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["number"], str)
    assert body["number"] == number
    assert body["status"] == "delivered"


def test_tc_04_cancelled_parcel():
    number = "1234567893"
    response = get_parcel(number)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["number"], str)
    assert body["number"] == number
    assert body["status"] == "cancelled"


def test_tc_05_existing_number_with_leading_zero():
    number = "0012345678"
    response = get_parcel(number)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["number"], str)
    assert len(body["number"]) == 10
    assert body["number"] == number
    assert body["status"] == "registered"


def test_tc_06_nine_digits():
    response = get_parcel("123456789")
    assert response.status_code == 400


def test_tc_07_eleven_digits():
    response = get_parcel("12345678901")
    assert response.status_code == 400


def test_tc_08_one_digit():
    response = get_parcel("1")
    assert response.status_code == 400


def test_tc_09_ten_identical_digits():
    response = get_parcel("1111111111")
    assert response.status_code == 400


def test_tc_10_ten_zeros():
    response = get_parcel("0000000000")
    assert response.status_code == 400


def test_tc_12_letter_in_ten_characters():
    response = get_parcel("12345A7890")
    assert response.status_code == 400


def test_tc_13_letter_appended_to_existing_number():
    number = "1234567890"
    response = get_parcel(number + "A")
    assert response.status_code == 400


def test_tc_14_space_inside_existing_number():
    number = "1234567890"
    response = get_parcel(number[:5] + " " + number[5:])
    assert response.status_code == 400


def test_tc_15_leading_space_before_existing_number():
    number = "1234567890"
    response = get_parcel(" " + number)
    assert response.status_code == 400


def test_tc_16_trailing_space_after_existing_number():
    number = "1234567890"
    response = get_parcel(number + " ")
    assert response.status_code == 400


def test_tc_17_dash_inside_existing_number():
    number = "1234567890"
    response = get_parcel(number[:5] + "-" + number[5:])
    assert response.status_code == 400


def test_tc_19_arabic_indic_digits():
    # Arabic-Indic digits 1 2 3 4 5 6 7 8 9 0, escaped to avoid right-to-left display issues
    number = "\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669\u0660"
    response = get_parcel(number)
    assert response.status_code == 400


def test_tc_20_valid_number_not_existing():
    response = get_parcel("9876543210")
    assert response.status_code == 404


def test_tc_21_one_digit_differs_from_identical():
    response = get_parcel("1111111112")
    assert response.status_code == 404


def test_tc_22_lowest_valid_number_with_leading_zeros():
    response = get_parcel("0000000001")
    assert response.status_code == 404
