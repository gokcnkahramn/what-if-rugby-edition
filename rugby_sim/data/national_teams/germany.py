"""Rugby Europe Championship player pool (via rugbydata) - Germany."""

from ._union_pool import lazy_pool_2026_via_wikipedia

CODE = "GER"

get_pool = lazy_pool_2026_via_wikipedia("GER")
