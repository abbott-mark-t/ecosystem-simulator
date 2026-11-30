# Deploying the Predator-Prey app

(For the Raspberry Pi version, see `predator_prey_pi/README.md`.)

`predator_prey/` is ready to copy as-is. It's generated from `src/`
(shared core + badge platform, see `src/ARCHITECTURE.md`); after editing
anything in `src/`, rebuild it with `python3 src/build.py badge predator_prey`.

This was built against a clone of https://github.com/badger/home . On the
other (unmanaged) computer:

1. `git clone https://github.com/badger/home.git` (or unzip this package
   standalone if you don't want the full repo there too).
2. Copy `predator_prey/` into `badge/apps/predator_prey/` in that clone.
3. Connect the badge over USB and confirm it's detected:
   ```bash
   python3 -m pip install mpremote
   mpremote devs
   # look for vendor/product id 2e8a:1101, "... Badger 2350 MicroPython"
   PORT=/dev/cu.usbmodemXXXX   # from the line above
   ```
4. Check whether the installed menu already supports custom icons:
   ```bash
   mpremote connect "$PORT" exec "print('load_picture' in open('/system/apps/menu/app.py').read())"
   ```
   If it prints `False`, you'll copy `menu_icon_patch/app.py` over the
   badge's `/system/apps/menu/app.py` in the same mass-storage session below
   (this file is the stock menu plus a small patch so apps' own `icon.png`
   shows up instead of a generic icon -- harmless to skip if you don't care
   about the icon).
5. Put the badge into USB mass-storage mode:
   ```bash
   mpremote connect "$PORT" exec "import powman; powman.reset_into_msc()"
   ```
   (The serial connection will drop with a "Device not configured" error --
   that's expected, the badge is rebooting into mass-storage mode.)
6. Wait for a `BADGER` volume to mount, then:
   ```bash
   BADGE_VOLUME="/Volumes/BADGER"   # adjust path/drive letter per OS
   cp -R predator_prey "$BADGE_VOLUME/apps/"
   cp menu_icon_patch/app.py "$BADGE_VOLUME/apps/menu/app.py"   # optional, see step 4
   diskutil eject "$BADGE_VOLUME"   # macOS; use your OS's safe-eject otherwise
   ```
7. Reboot back to normal mode and confirm the app is there:
   ```bash
   mpremote connect "$PORT" reset
   mpremote connect "$PORT" fs ls :/system/apps/predator_prey
   ```
8. "Predator-Prey" should now appear in the badge's app menu.

## Controls (also in predator_prey/README.md)

- UP / DOWN buttons: zoom in / out
- LEFT / RIGHT buttons: previous / next species (the focus, outlined in the
  census row)
- SELECT button: follow the focus species on / off (an individual at x4, the
  whole species at x1/x2)
- Touch D-pad (gold pads above the screen): moves the camera, or steers the
  followed individual ("god mode", analog speed)
- Back pad: next member on screen; Select pad: hide / show all overlays
  (LEFT / RIGHT / SELECT bring them back); Home pad: debug overlay; Menu pad:
  nothing (tap each)
- Tilt the badge (flat or worn on a lanyard, both auto-detected): blows the
  creatures on screen (except the one you're following); a compass in the
  top-right shows the wind direction. Auto-flip to upside-down is disabled
  while the app runs
- Shake the badge: "shake!" appears and half or more of the creatures scatter
  (debug overlay shows the live shake score; threshold 0.4)

## Known open items to validate on hardware

- Frame rate: measured at 10-15 fps on the badge with the ten-species
  population. If changes make it slow, lower `max_population` per species
  in `predator_prey/species.py` (or raise `THINK_GROUPS` in
  `predator_prey/world.py`); the debug overlay (Home pad) shows fps.
- Tilt direction (`TiltFilter` in `predator_prey/filters.py`) hasn't been confirmed against
  real screen-space directions -- flip signs there if tilting feels backwards.
- Analog D-pad: the app reads the touch chip (CAP1208, address 0x28) directly
  over the internal I2C bus, read-only, for partial-touch strength
  (`predator_prey/touchchip.py`; D-pad channels CAP1 up, CAP2 right, CAP3
  down, CAP4 left). If touch or tilt ever stop responding while
  the app runs, that shared bus is the first suspect -- the debug overlay's
  last line shows the chip status.
- The Home touch pad is used (tap: debug overlay), read only through
  `badge.touched()`; touching it has not been seen to leave the app, but if
  your firmware treats Home as "exit", that tap would do that instead.
