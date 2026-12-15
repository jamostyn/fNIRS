# Licence texts kept in the project

`tools/collect_notices.py` copies these into the built app and stops the build when one is missing. Each
file must start with a line saying where the text came from.

- `pygame-LGPL-2.1.txt`: the LGPL 2.1 text pygame is released under.
- `SDL2-zlib.txt`: the zlib licence of SDL2, SDL2_ttf, SDL2_mixer and SDL2_image, with their copyright lines.
- `pygame-wheel-libraries.txt`: the licence texts of the other libraries inside the pygame package.
- `freefont-GPL-3-font-exception.txt`: the licence of pygame's default font (GNU FreeFont).

Python's and Tcl/Tk's texts are taken from the installed Python at build time.
