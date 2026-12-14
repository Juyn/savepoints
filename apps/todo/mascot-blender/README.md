# Pompon in Blender

Reference renders of the mascot, to compare with (and tune) the real-time three.js version in `../kiosk/mascot3d.js`.
Built only from primitives and particle hair by `pompon.py`, so everything is a parameter.

    blender -b --factory-startup --python pompon.py -- --mood joy --out /tmp/pompon.png --size 720 --samples 32 --density 0.8
    python3 composite.py /tmp/pompon.png /tmp/pompon-bg.png    # soft background + ground shadow

Moods: neutral, joy, sad. `--hue` recolours the fur (same degrees as the app). Tested with Blender 5.3.1, Cycles on CPU
(about one minute per 720 px image on 4 cores).

## Photo-realistic pass

`photoreal.py` rebuilds the scene of `pompon.py` (left untouched) and upgrades it: studio HDRI (bundled with Blender),
paper backdrop with a real floor, 100 mm f/2.8 depth of field on the eyes, denser clumped fur with darker roots,
iris fibres and a wet cap over each iris, subsurface teeth and tongue, light bloom.

    blender -b --factory-startup --python photoreal.py -- --mood joy --out renders/pompon-photo-joy.png
    # defaults: --size 1400 --samples 512 --density 1.6 --hdri studio.exr; add --cpu without a GPU

Uses OptiX (or CUDA) when a NVIDIA GPU is there: a few minutes per image on an RTX 3080.
Renders: `renders/pompon-photo-{joy,neutral,sad}.png`.
