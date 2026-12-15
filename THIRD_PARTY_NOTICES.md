# Third-party components

The released app is the experiment itself. It is built with the components below. Their licence texts are
copied into the built app (`notices/libraries/`) by `tools/collect_notices.py`, and the build stops if one is
missing.

| Component | Licence |
|---|---|
| pygame 2.6.1 | LGPL 2.1 |
| SDL2, SDL2_ttf, SDL2_mixer, SDL2_image (inside the pygame package) | zlib |
| FreeType, libpng, libjpeg, libtiff, libwebp, zlib, libogg, libvorbis, libopus, libFLAC, libmpg123, libsndfile and the others inside the pygame package | various (BSD-style, MIT, zlib, FTL, LGPL) |
| pygame's default font (FreeSansBold, from GNU FreeFont) | GPL 3 with the font exception |
| Python | PSF |
| Tcl/Tk (the start menu) | Tcl/Tk (BSD-style) |
| PyInstaller (builds the app; its boot loader is inside it) | GPL 2 with an exception that allows any program |

## Where each licence text came from (copied 2026-12-14)

The texts are in `licenses/`; each file starts with its source and each block inside names its link.
Versions are those pygame 2.6.1's own build scripts name (github.com/pygame/pygame, tag 2.6.1,
`buildconfig/manylinux-build/docker_base`).

| File | Holds | Source (all copied 2026-12-14) |
|---|---|---|
| `pygame-LGPL-2.1.txt` | pygame 2.6.1 | github.com/pygame/pygame, `docs/LGPL.txt` |
| `SDL2-zlib.txt` | SDL2 2.28.4, SDL2_image 2.0.5, SDL2_ttf 2.20.1, SDL2_mixer 2.6.3 | github.com/libsdl-org (SDL, SDL_image, SDL_ttf, SDL_mixer), release tags |
| `pygame-wheel-libraries.txt` | zlib-ng 2.0.6, libpng 1.6.37, libjpeg-turbo 2.1.4, libtiff 4.4.0, libwebp 1.3.2, brotli 1.0.9, bzip2 1.0.8, FreeType 2.12.1, HarfBuzz 5.1.0, libmodplug 0.8.8.5, libogg 1.3.5, libvorbis 1.3.7, libFLAC 1.3.4, opus 1.3.1, opusfile 0.12, libsamplerate 0.2.2, libsndfile 1.1.0, FluidSynth 2.2.8, GLib 2.80.0, gettext 0.21 (libintl), PortMidi 2.0.3, mpg123 1.30.2 | each project's repository (github.com; gettext at git.savannah.gnu.org). libtiff: libsdl-org's copy; libmodplug: the maintained repository copy; mpg123: a public copy of its COPYING file (mpg123.de refused the download) |
| `freefont-GPL-3-font-exception.txt` | GNU FreeFont (pygame's default font) | gnu.org/software/freefont/license.html and gnu.org/licenses/gpl-3.0.txt |

Licence names above come from the components' own descriptions.

This program's own licence is in `LICENSE` (MIT).
