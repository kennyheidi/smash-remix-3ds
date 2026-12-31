"""Leaves fighters out of the next build.

choose_fighters.py                          everybody is in
choose_fighters.py --without tifa,gex       without these; their versions (Japanese, polygon ...) go with them
choose_fighters.py --list                   the names

Writes include/remix_removed_fighters.h, which port/remix/remix_css_roster.h of BattleShip Remix reads. The fighters are gone from the
select screens, Random, the demos, Remix 1P and All-Star. Their data stays in the build, because other fighters use parts of it.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / 'include' / 'remix_removed_fighters.h'
# name: number in the game. The build page (site) has the same names.
GRID = {
    'marina': 0x3F, 'dr-mario': 0x20, 'luigi': 0x04, 'mario': 0x00, 'donkey-kong': 0x02, 'link': 0x05, 'samus': 0x03,
    'captain-falcon': 0x07, 'ganondorf': 0x1E, 'sonic': 0x3B, 'dedede': 0x40, 'young-link': 0x1F, 'ness': 0x0B, 'yoshi': 0x06,
    'kirby': 0x08, 'fox': 0x01, 'pikachu': 0x09, 'jigglypuff': 0x0A, 'falco': 0x1D, 'sheik': 0x3E, 'goemon': 0x41, 'crash': 0x48,
    'wario': 0x21, 'peach': 0x49, 'bowser': 0x34, 'wolf': 0x37, 'conker': 0x38, 'mewtwo': 0x39, 'marth': 0x3A, 'banjo': 0x44,
}
BONUS = {
    'dark-samus': 0x22, 'lucas': 0x26, 'peppy': 0x42, 'slippy': 0x43, 'roy': 0x4A, 'dr-luigi': 0x4B, 'lanky-kong': 0x4C,
    'dragon-king': 0x47, 'ebisumaru': 0x46, 'mad-piano': 0x36, 'pichu': 0x60, 'young-zelda': 0x61, 'gilbert': 0x62, 'cloud': 0x63,
    'tifa': 0x51, 'gex': 0x52, 'brian': 0x53, 'shantae': 0x54,
}
NAMES = GRID | BONUS
FEWEST = 4


def versions(removed, roster):
    """The Japanese, European and polygon versions of the removed fighters."""
    rows = re.findall(r'\{0x([0-9A-F]+), "([^"]+)", 0x([0-9A-F]+), \w+, 0x\w+, \d+, \d+, REMIX_VARIANT_(\w+)', roster)
    by_id = {int(number, 16): name for number, name, _, _ in rows}
    names = {by_id[number] for number in removed}
    return {int(number, 16) for number, name, parent, kind in rows
            if (kind in ('J', 'E') and int(parent, 16) in removed) or (kind == 'POLYGON' and name[1:] in names)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--without', default='')
    parser.add_argument('--check', action='store_true', help='only look whether the names are right')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()
    if args.list:
        print(' '.join(NAMES))
        return
    chosen = sorted({name for name in re.split(r'[,\s]+', args.without.lower()) if name})
    unknown = [name for name in chosen if name not in NAMES]
    if unknown:
        sys.exit(f'No fighter called {", ".join(unknown)}. The names: {" ".join(NAMES)}')
    if len(NAMES) - len(chosen) < FEWEST:
        sys.exit(f'At least {FEWEST} fighters have to stay.')
    if all(name in chosen for name in GRID):
        sys.exit('At least one fighter of the big grid has to stay.')
    if args.check:
        return
    if not chosen:
        HEADER.unlink(missing_ok=True)
        print('Every fighter is in')
        return
    removed = {NAMES[name] for name in chosen}
    from build import UPSTREAM
    removed |= versions(removed, (Path(UPSTREAM) / 'port/remix/remix_roster_data.h').read_text())
    HEADER.write_text('/* Written by tools/choose_fighters.py. Without: ' + ', '.join(chosen) + ' */\n'
                      + '#define REMIX_REMOVED_FIGHTERS ' + ', '.join(f'0x{number:02X}' for number in sorted(removed)) + '\n')
    print('Without ' + ', '.join(chosen))


if __name__ == '__main__':
    main()
