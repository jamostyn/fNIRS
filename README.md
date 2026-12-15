# fNIRS Experiment

Participant-facing task software for an fNIRS study on how breathing style affects cerebral blood flow
(breathing exercises, an n-back task, a questionnaire).

- **Mac app (Apple chip):** the newest release has a disk image, `fNIRS-Experiment-vX.Y.Z-mac-apple-silicon.dmg`,
  with its `.sha256` file. The app never connects to the internet and never looks for updates.
- **From source:** Python 3.11 with the libraries in `requirements.txt`; run `python main.py` or `python launcher.py`
  from this folder. More: `docs/running-the-experiment.md`, `docs/architecture.md`.
- **Tests:** `SDL_VIDEODRIVER=dummy python -m unittest discover -s tests -t .` They use made-up recordings only;
  GitHub runs them on a Mac with an Apple chip for every push to the `dev-tests` branch.
- **Windows:** not supported and not tested; the task is not planned for it.

No participant or pilot data is in this repository, and none ever will be.

Licence: MIT (`LICENSE`). The libraries the app is built with are listed in `THIRD_PARTY_NOTICES.md`.
