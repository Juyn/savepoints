# Pompon in Blender

Reference renders of the mascot, to compare with (and tune) the real-time three.js version in `../kiosk/mascot3d.js`.
Built only from primitives and particle hair by `pompon.py`, so everything is a parameter.

    blender -b --factory-startup --python pompon.py -- --mood joy --out /tmp/pompon.png --size 720 --samples 32 --density 0.8
    python3 composite.py /tmp/pompon.png /tmp/pompon-bg.png    # soft background + ground shadow

Moods: neutral, joy, sad. `--hue` recolours the fur (same degrees as the app). Tested with Blender 5.3.1, Cycles on CPU
(about one minute per 720 px image on 4 cores).
