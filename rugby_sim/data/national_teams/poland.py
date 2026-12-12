"""Rugby Europe Championship player pool (via rugbydata) - Poland."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "POL"

get_pool = lazy_pool_2026_via_wikipedia("POL")
