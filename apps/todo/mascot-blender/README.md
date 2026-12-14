# Pompon in Blender

Photorealistic studio renders of the mascot (Cycles): particle fur (about 1.5 million strands), glass corneas over a
recessed iris, a real mouth cavity with gums, teeth and tongue, ridged horns, claws, softboxes on a paper backdrop,
depth of field. Everything is built by `pompon.py` from code, so proportions, colours and expressions are parameters.

    blender -b --factory-startup --python pompon.py -- --mood joy --out /tmp/pompon.png --size 1200 --samples 160
    blender -b --factory-startup --python pompon.py -- --mood sad --out /tmp/sad.png --device gpu --size 2400 --samples 256

- `--mood` neutral, joy, sad. `--hue` recolours the fur (same degrees as the app).
- `--density 0.2 --size 480 --samples 24` gives a preview in under a minute on 4 CPU cores.
- `--view front` looks straight at him; `--transparent` drops the backdrop (transparent PNG, for compositing in the app).
- `--device gpu` uses OptiX/CUDA/HIP/oneAPI/Metal when available.

Tested with Blender 5.3. `composite.py` puts a transparent render on a soft background with a ground shadow.
These renders are the visual reference for the real-time three.js version in `../kiosk/mascot3d.js`.
