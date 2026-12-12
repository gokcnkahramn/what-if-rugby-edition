"""Rugby Europe Championship player pool (via rugbydata) - Switzerland."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "SUI"

get_pool = lazy_pool_2026_via_wikipedia("SUI")
