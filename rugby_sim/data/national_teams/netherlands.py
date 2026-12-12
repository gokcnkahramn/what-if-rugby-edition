"""Rugby Europe Championship player pool (via rugbydata) - Netherlands."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "NED"

get_pool = lazy_pool_2026_via_wikipedia("NED")
