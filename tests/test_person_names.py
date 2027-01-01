"""One person has one name, however a page or a data set writes it."""

import re

import pytest

from rugby_sim.data.sources.club_pages import parse_senior_squad
from rugby_sim.data.sources.master_catalog import get_master_catalog
from rugby_sim.data.sources.person_names import plain_name
from rugby_sim.data.sources.wikipedia_squad import listed_player


@pytest.mark.parametrize("written, name", [
    ("Freddie Steward", "Freddie Steward"),
    ("[[:fr:Zaccharie Affane|Zaccharie Affane]]", "Zaccharie Affane"),
    ("[[:fr:Victor Levas|Victor Lebas]]", "Victor Lebas"),
    ("[[:FR:Maxime Mathy]]", "Maxime Mathy"),
    ("[[Alex Corbisiero|Corbisiero]]", "Alex Corbisiero"),
    ("[[Jack Clifford (rugby)|Clifford]]", "Jack Clifford"),
    ("[[Gérald Merceron|G. Merceron]]", "Gérald Merceron"),
    ("[[Emyr Lewis (rugby union)]] ([[Captain (sports)|c]])", "Emyr Lewis"),
    ("{{ill|Giorgi Akhaladze|lt=Giorgi Akhaladze|fr}}", "Giorgi Akhaladze"),
    ("{{ill|Luka Beridze (rugby union)|ka}}", "Luka Beridze"),
    ("{{sortname|Schalk|van der Merwe|dab=rugby union, born 1990}}", "Schalk van der Merwe"),
    ("{{sortname|Ben Axten-Burrett|nolink=1}}", "Ben Axten-Burrett"),
    ("{{sortname|Michael|Lynagh}} ([[Captain (sports)|c]])", "Michael Lynagh"),
    ("[[Peter O'Mahony]] ([[Vice-captain (sports)|vc]])", "Peter O'Mahony"),
    ("{{sortname|James|Hanson}} <sup>1</sup>", "James Hanson"),
    ("[[Scott Baldwin (rugby union)|Scott Baldwin]] ‡", "Scott Baldwin"),
    ("{{sortname|Jake|Ball|nolink=1}} ‡", "Jake Ball"),
    ("{{flagicon|SAM}} [[Gavin Williams (rugby union)|Gavin Williams]]", "Gavin Williams"),
    ("*Meli *Derenalagi", "Meli Derenalagi"),
    ("Wavell Wakefield, 1st Baron Wakefield of Kendal", "Wavell Wakefield"),
    ("Taqele Naiyaravoro<ref name=\"a\">Moved in May</ref>", "Taqele Naiyaravoro"),
])
def test_a_name_loses_everything_that_is_not_the_name(written, name):
    assert plain_name(written) == name


def test_a_club_page_may_link_a_player_to_another_language():
    page = """==Current squad==
{{Rugby union squad start}}
'''Hookers'''
{{RU squad player|FRA|[[:fr:Yanis Boulassel|Yanis Boulassel]]|nolink=y}}
{{RU squad player|GEO|{{ill|Giorgi Akhaladze|lt=Giorgi Akhaladze|fr}}|cap=y|nolink=y}}
{{RU squad player|ENG|Jamie George|cap=y}}
{{Rugby union squad end}}"""
    assert [(p["name"], p["nat"], p["capped"]) for p in parse_senior_squad(page)] == [
        ("Yanis Boulassel", "FRA", False), ("Giorgi Akhaladze", "GEO", True), ("Jamie George", "ENG", True)]


@pytest.mark.parametrize("line, player", [
    ("{{nat rs player|pos=HK|name={{sortname|Luka|Goginava}}|age={{Birth date and age|1999|1|2}}|caps=8|club=[[Black Lion|Lion]]}}",
     {"pos": "HK", "name": "Luka Goginava", "caps": 8, "club": "Lion"}),
    ("{{nat rs player|pos=HK|name={{sortname|Leonel|Oviedo}}|caps=4|club=[[Western Force]]|clubnat=AUS}}",
     {"pos": "HK", "name": "Leonel Oviedo", "caps": 4, "club": "Western Force"}),
    ("{{nat rs player|pos=LK|name=[[William Meyer (rugby union)]] ([[Captain (sports)|c]])|age=2|caps=|club=}}",
     {"pos": "LK", "name": "William Meyer", "caps": 0, "club": None}),
    ("{{nat rs player|pos=PR|name={{sortname|Ben Axten-Burrett|nolink=1}}|caps= 3}}",
     {"pos": "PR", "name": "Ben Axten-Burrett", "caps": 3, "club": None}),
    ("{{nat rs player|pos=PR|name=|caps=3}}", None),
    ("Some text about the squad", None),
])
def test_every_squad_page_is_read_by_the_same_rules(line, player):
    assert listed_player(line) == player


def test_no_leftovers_in_the_whole_catalogue():
    odd = {player.name for player in get_master_catalog() if re.search(r"[:*{}\[\]|=,\d()]", player.name)}
    assert odd == set()
