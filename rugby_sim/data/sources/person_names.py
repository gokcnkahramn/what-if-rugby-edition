"""Finds the name of a person in what a page or a data set wrote."""

from __future__ import annotations

import re

_FOOTNOTE_MARK = re.compile("[*†‡§]|'''")
_REFERENCE = re.compile(r"<ref[^>]*/>|<ref.*?</ref>", re.S)
_TEMPLATE = re.compile(r"\{\{\s*([^{}|]*)\|([^{}]*)\}\}")
_LINK = re.compile(r"\[\[:?(?:[a-z]{2,3}:)?([^\[\]|]*)(?:\|([^\[\]]*))?\]\]", re.I)
_ANOTHER_LANGUAGE = re.compile(r"^:[a-z]{2,3}:", re.I)
# " (rugby union)", " ([[Captain (sports)|c]])", " <sup>1</sup>", ", 1st Baron Wakefield"
_WHAT_FOLLOWS_A_NAME = re.compile(r"\s*(?:[(\[<]|,\s*\d).*$", re.S)
# {{ill|page|lt=shown|fr}} links to another language; any template that isn't
# here says something else about him ({{suboff|48}}, {{flagicon|ENG}}).
_AROUND_A_NAME = ("ill", "interlanguage link", "nowrap")


def plain_name(written: str) -> str:
    """'[[:fr:Victor Levas|Victor Lebas]]' -> 'Victor Lebas',
    '{{sortname|Schalk|van der Merwe|dab=lock}}' -> 'Schalk van der Merwe',
    '[[Alex Corbisiero|Corbisiero]] ([[Captain (sports)|c]])' -> 'Alex Corbisiero'."""
    text = _FOOTNOTE_MARK.sub("", _REFERENCE.sub("", written))
    text = _TEMPLATE.sub(_from_template, text).strip()
    link = _LINK.match(text)
    if link:
        text = _from_link(link)
    text = _ANOTHER_LANGUAGE.sub("", text)
    text = _WHAT_FOLLOWS_A_NAME.sub("", text)
    return " ".join(text.split())


def _from_template(template: re.Match) -> str:
    kind = template.group(1).strip().lower()
    parts = [part.strip() for part in template.group(2).split("|")]
    unnamed = [part for part in parts if "=" not in part]
    if kind == "sortname":
        return " ".join(unnamed[:2])
    shown = [part[3:] for part in parts if part.startswith("lt=")]
    return (shown + unnamed + [""])[0] if kind in _AROUND_A_NAME else ""


def _from_link(link: re.Match) -> str:
    """What is shown can be the surname alone or "G. Merceron", then the page
    has the full name."""
    page, shown = link.group(1).strip(), (link.group(2) or "").strip()
    return shown if " " in shown and "." not in shown else page
