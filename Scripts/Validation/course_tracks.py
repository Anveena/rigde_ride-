"""Independent 120 Hz position traces and hand-authored plane arrivals for G26."""
from World import course_pb2 as pb

# Keys are absolute (step, X, Y, Z) in cm. Seats 1 and 2 share XY below
# and above the bridge. Seat 4 cuts the bend of 3. Seat 5 leaves and rejoins.
_PATH = {
    2: [(200, 4000, 0, 320), (280, 6000, 0, 320)],
    3: [(240, 5000, 1800, 0)],
    4: [(160, 3000, 600, 0), (320, 7000, 600, 0)],
    5: [(200, 4000, -1400, 0), (280, 6000, 0, 0)],
}

# All depart the merge at step 360. Include a stop before the gate, a stop
# on it, an out-of-width crossing followed by a return through the opening,
# and approaches where neither endpoint is the intersection.
_TAIL = {
    1: [(439, 9980, -40, 0), (440, 10020, -40, 0)],
    2: [(439, 9990, 40, 0), (440, 10030, 40, 0)],
    3: [(449, 9990, 150, 0), (450, 10010, 150, 0)],
    4: [(459, 9990, 250, 0), (460, 10010, 250, 0)],
    5: [(469, 9990, -250, 0), (470, 10010, -250, 0)],
    6: [(479, 9990, 0, 0), (480, 10010, 0, 0), (500, 10200, 0, 0),
        (519, 10010, 0, 0), (520, 9990, 0, 0), (540, 9800, 0, 0),
        (559, 9990, 0, 0), (560, 10010, 0, 0)],
    7: [(489, 9990, 900, 0), (490, 10010, 900, 0), (520, 10200, 500, 0),
        (549, 10010, 100, 0), (550, 9990, 100, 0)],
    8: [(497, 9850, 0, 0), (503, 10210, 0, 0)],  # 60 cm/step, 259.2 km/h
    9: [(509, 9990, 0, 208), (510, 10010, 0, 212), (560, 10600, 0, 0)],
    10: [(519, 9990, 0, 348), (520, 10010, 0, 354), (590, 10600, 0, 0)],
    11: [(529, 9990, 804, 0), (530, 10010, 796, 0)],
    12: [(539, 9990, -805, 0), (540, 10010, -797, 0)],
    13: [(549, 9990, -800, 350), (550, 10010, -800, 350), (600, 10500, -800, 0)],
    14: [(560, 10000, 0, 0), (580, 10000, 0, 0), (600, 10200, 0, 0)],
    15: [(560, 9999, 0, 0)],
    16: [(569, 9990, 0, -50), (570, 10010, 0, -50), (580, 10100, 0, 0)],
}

# Seat, arrival step, step fraction, direction, intersection Y/Z, in aperture.
# Keep this independent of the implementation, including the out-of-bounds hits.
_EXPECTED = [
    (1, 440, .5, 1, -40, 0, True),
    (2, 440, .25, 1, 40, 0, True),
    (3, 450, .5, 1, 150, 0, True),
    (4, 460, .5, 1, 250, 0, True),
    (5, 470, .5, 1, -250, 0, True),
    (6, 480, .5, 1, 0, 0, True),
    (6, 520, .5, -1, 0, 0, True),
    (6, 560, .5, 1, 0, 0, True),
    (7, 490, .5, 1, 900, 0, False),
    (7, 550, .5, -1, 100, 0, True),
    (8, 500, .5, 1, 0, 0, True),
    (9, 510, .5, 1, 0, 210, True),
    (10, 520, .5, 1, 0, 351, False),
    (11, 530, .5, 1, 800, 0, True),
    (12, 540, .5, 1, -801, 0, False),
    (13, 550, .5, 1, -800, 350, True),
    (14, 560, 1., 1, 0, 0, True),
    (16, 570, .5, 1, 0, -50, True),
]


def make_tracks(space, driver):
    """Produce 601 samples per player and a separate 18-event reference."""
    grid = {slot.seat: slot.feet for slot in space.layout.grid}
    controls = {control.seat: control for control in driver.controls}
    if len(driver.controls) != 16 or grid.keys() != controls.keys() or set(controls) != set(_TAIL):
        raise ValueError("Expected one driver and start slot for each seat 1..16")
    replay = pb.Replay(race=driver.race, revision=space.revision)
    expected = pb.Crossings(race=driver.race, revision=space.revision)
    for seat, tail in _TAIL.items():
        start = grid[seat]
        control = controls[seat]
        track = replay.tracks.add(player=control.player, generation=control.generation)
        track.samples.add(step=0, point=start)
        keys = [(0, start.x, start.y, start.z), (120, 2000, 0, 0),
                *_PATH.get(seat, ()), (360, 8000, 0, 0), *tail]
        if keys[-1][0] < 600:
            keys.append((600, *keys[-1][1:]))
        for (first, *a), (last, *b) in zip(keys, keys[1:]):
            for step in range(first+1, last+1):
                p = track.samples.add(step=step).point
                p.x, p.y, p.z = (u+(v-u)*(step-first)/(last-first) for u, v in zip(a, b))

    for seat, step, fraction, direction, y, z, inside in _EXPECTED:
        control = controls[seat]
        event = expected.events.add(player=control.player, generation=control.generation,
                                    step=step, fraction=fraction, direction=direction, inside=inside)
        event.point.x, event.point.y, event.point.z = 10000, y, z
    expected.events.sort(key=lambda event: (event.step, event.player))
    return replay, expected
