"""Gex's lines: what each is for, and its number among the clips of the disc. Repeated names are takes to pick from."""

from work_paths import WORKSPACE
CLIPS = (
    ('light', 1), ('light', 13), ('light', 28),                 # Bam! / Tag ya! / Eat this!
    ('smash1', 11), ('smash2', 29), ('smash3', 25),             # Big hurt! / Lights out! / Karate chop!
    ('nsp', 39), ('nsp', 40),                                   # Tongue slapped! / Snagged it!
    ('usp', 10), ('dsp', 79), ('heavy', 64),                    # Swinging, baby! / Boring! / I need this!
    ('damage', 72), ('dead', 228), ('star', 50),                # (yelp) / Dude! / I'm outta here!
    ('dizzy', 15), ('asleep', 27),                              # Say what? / Nap time.
    ('select', 756),                                            # It's tail time!
    ('win', 54), ('win', 32), ('win', 52), ('win', 53),         # I am just that good. / I am the greatest! / That is how it's done. / Awesome, baby!
    ('taunt', 16), ('taunt', 20), ('taunt', 17), ('taunt', 31), ('taunt', 35), ('taunt', 157), ('taunt', 156),
    ('upsmash', 85), ('dsmash', 23), ('uptilt', 3),             # Great balls of fire! / Forget about it! / I eat you.
    ('jump', str(WORKSPACE / 'gex/sfx/002')),                                     # not a line: his hop, one of the game's effects (gex/tools/sfx.py)
)
