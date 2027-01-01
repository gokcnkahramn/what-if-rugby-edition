"""What `RugbyEdition.exe` runs (`rugby_sim.spec`): the same as `python -m rugby_sim.webapp`."""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()  # the worker processes (`data/sources/prepare.py`) start this exe as well
    print("What If Rugby Edition is starting ...", flush=True)  # the first time it takes a while until there is more to say

    from rugby_sim.webapp import main

    main()
