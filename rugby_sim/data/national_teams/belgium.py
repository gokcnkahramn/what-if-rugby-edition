"""Rugby Europe Championship player pool (via rugbydata) - Belgium."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "BEL"

get_pool = lazy_pool_2026_via_wikipedia("BEL")
