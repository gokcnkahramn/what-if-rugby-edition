"""Rugby Europe Championship player pool (via rugbydata) - Russia."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "RUS"

get_pool = lazy_pool_2026_via_wikipedia("RUS")
