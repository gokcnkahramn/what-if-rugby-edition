"""Phase 1 skeleton of the spatial (individually-simulated) rugby engine.

See `SPATIOTEMPORAL.md` (repo root) for the full brief. This package is
additive and standalone: nothing in `rugby_sim/engine/match_engine.py`,
any `api_*.py` blueprint, or the existing frontend imports from here yet.

Phase 1 scope only: pitch/state data model + a fixed-timestep simulation
loop that places 30 agents in formation and holds them there. No AI
decisions (Phase 2), no passing/tackling (Phase 3), no rucks (Phase 4),
no scrums/lineouts/kicking (Phase 5), no UI/game-mode wiring (Phase 6-7).
"""
