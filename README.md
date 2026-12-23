[![make.fun](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![rank](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/afox63375-maker/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/rank.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![reward](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/afox63375-maker/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/reward.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)

# Corgi Astronaut Slurping Ramen in Zero Gravity

A cheerful corgi in a white-and-teal spacesuit floats inside a cabin,
visor flipped open, slurping instant ramen from a floating red cup.
Because there is no gravity, the noodles never fall: they spiral
through the air from the chopsticks straight into the corgi's mouth,
while broth droplets, spring-onion rings, a halved egg and a slice of
narutomaki drift around the cabin. A big round window behind the
corgi looks out on Earth and the stars.

The whole 1024x1024 image is drawn by `main.py` using only the Python
standard library: a small scanline rasteriser (ellipses, polygons,
capsules, arcs and gradients) renders the scene at 2x size and
box-downscales it for antialiasing, and a hand-written PNG encoder
(zlib + struct) writes the file. No Pillow, no numpy, no image assets.

## How to run

```sh
MAKEFUN_OUTPUT_DIR=out python3 main.py
```

That writes the picture to `out/entry.png`; without the environment
variable it falls back to `/output/entry.png`.
