"""PyInstaller entry point - thin wrapper so `Analysis()` has a real script
to start from (PyInstaller can't target a `-m` module invocation directly).
Does exactly what `python -m rugby_sim.webapp` does."""
from rugby_sim.webapp import main

if __name__ == "__main__":
    main()
