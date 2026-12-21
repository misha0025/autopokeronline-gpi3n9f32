"""Estimate active opponents from visible card backs on the five-seat table."""
STRIPS = [(8, 124, 47, 131), (310, 124, 350, 131),
          (8, 632, 47, 640), (310, 632, 350, 640)]


def active_opponents(image):
    count = 0
    for box in STRIPS:
        pixels = image.crop(box).convert("RGB").get_flattened_data()
        red = sum(r > 150 and r > g * 1.35 and r > b * 1.25 for r, g, b in pixels)
        fraction = red / len(pixels)
        if fraction >= .12:
            count += 1
        elif fraction > .035:
            raise ValueError("Uncertain opponent seat")
    if not count:
        raise ValueError("No visible opponents")
    return count
