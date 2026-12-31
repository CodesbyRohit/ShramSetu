import uuid
from datetime import date, timedelta

import pytest

from app import matching
from app.matching import Listing, canonical_locality, find, locality_match

TODAY = date(2026, 12, 31)


def job(n, skills=("mason",), locality="अंधेरी", pay=90000, starts=1, days=10, open=True):
    return Listing(uuid.UUID(int=n), skills, locality, pay, TODAY + timedelta(days=starts), days, open)


def ids(matches):
    return [m.listing.id.int for m in matches]


def run(listings, **kwargs):
    return find(listings, **{"skills": {"mason", "tiler"}, "locality": "अंधेरी", "today": TODAY} | kwargs)


@pytest.mark.parametrize("said,place", [
    ("अंधेरी", "अंधेरी"), ("मैं अंधेरी, मुंबई में", "अंधेरी"), ("Andheri", "अंधेरी"), ("नवी मुंबई", "नवी मुंबई"),
    ("ठाण्यात", "ठाणे"), ("मुंबई", "मुंबई"), ("रामपुर", None), ("अंधेरी या ठाणे", None), ("", None), (None, None),
])
def test_only_one_known_place_is_accepted(said, place):
    assert canonical_locality(said) == place


@pytest.mark.parametrize("worker,listed,result", [
    ("अंधेरी", "अंधेरी", "same"), ("मुंबई", "कुर्ला", "within"), ("अंधेरी", "कुर्ला", "city"),
    ("अंधेरी", "ठाणे", "other"), ("मुंबई", "नवी मुंबई", "other"), (None, "ठाणे", "unknown"),
])
def test_locality_levels(worker, listed, result):
    assert locality_match(worker, listed) == result


def test_order_is_skills_then_area_then_pay_then_start_then_id():
    listings = [
        job(1, locality="ठाणे", pay=200000),
        job(2, locality="कुर्ला"),
        job(3, pay=80000),
        job(4, starts=5),
        job(6), job(5),  # identical apart from id
        job(7, skills=("mason", "tiler"), locality="ठाणे", pay=50000),
    ]
    expected = [7, 5, 6, 4, 3, 2, 1]
    assert ids(run(listings)) == expected
    assert ids(run(listings[::-1])) == expected


def test_closed_finished_and_other_trades_are_left_out():
    listings = [job(1, open=False), job(2, starts=-10, days=10), job(3, starts=-9, days=10), job(4, skills=("cook",))]
    assert ids(run(listings)) == [3]  # its last day is today


def test_no_known_trade_means_no_results_and_no_known_place_means_unknown():
    assert run([job(1)], skills=set()) == []
    assert run([job(1)], locality=None)[0].locality == "unknown"


def test_filters_are_hard_limits():
    listings = [job(1, pay=90000), job(2, pay=89950), job(3, locality="कुर्ला", pay=99000)]
    assert ids(run(listings, min_daily_pay_paise=90000)) == [1, 3]  # area before pay
    assert ids(run(listings, only_locality=True)) == [1, 2]
    assert ids(run(listings, locality="मुंबई", only_locality=True)) == [3, 1, 2]


def test_every_listing_locality_is_understood():
    for place in (matching.CITY, *matching.JOB_LOCALITIES):
        assert canonical_locality(place) == place
