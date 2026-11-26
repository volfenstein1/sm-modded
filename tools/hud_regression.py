#!/usr/bin/env python3
"""Build/run identical scenarios under three HUD policies; retain all artifacts.
Usage: hud_regression.py SMRUN CONFIGURED_SCRATCH_BUILD OUTPUT [--scenarios LIST]
Requires Pillow, NumPy, cmake, llvm-nm. Never use the playable build directory.
Optional --goldens DIR compares complete hidden frames with reviewed PNGs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
from room_compare import syms, read_var

DEFAULT = 'hud-xray-statue,hud-xray,hud-power-bomb,hud-save-room,lava-aab5,cb-rain,cb-pb-fog,ceres-boom'

def run(argv, log, env=None):
    with log.open('w') as f:
        subprocess.run(argv, stdout=f, stderr=subprocess.STDOUT, env=env, check=True)

def compare(a, b, start, destination):
    x = np.asarray(Image.open(a).convert('RGB'))
    y = np.asarray(Image.open(b).convert('RGB'))
    if x.shape != (160, 240, 3) or y.shape != x.shape:
        raise ValueError(f'Unexpected screenshot dimensions: {a}, {b}')
    bad = np.any(x != y, axis=2)
    bad[:start] = False
    count = int(bad.sum())
    if count:
        diff = x.copy() // 3
        diff[bad] = (255, 0, 0)
        Image.fromarray(np.concatenate([x, y, diff], axis=1)).save(destination)
    return count

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('smrun', type=Path)
    p.add_argument('build', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--scenarios', default=DEFAULT)
    p.add_argument('--goldens', type=Path)
    p.add_argument('--frames', type=int, default=150000)
    a = p.parse_args()
    a.smrun, a.build, a.output = (v.resolve() for v in (a.smrun, a.build, a.output))
    a.output.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    for key in ('STATE','SAVE','KEYS','PRE_KEYS','AFTER','FORK','DUMP','AUDIO','STATE_OUT'):
        env.pop(key, None)
    env.update(SHOT_ON='tour: shot', STOP_ON='scenario: all done')
    symbols = {}
    for mode, name in enumerate(('visible', 'hidden', 'toggle')):
        d = a.output / name
        d.mkdir()
        run(['cmake', '-B', str(a.build), '-DSM_SCENARIOS=ON',
             f'-DSM_SCENARIO_ONLY={a.scenarios}', f'-DSM_HUD_TEST_MODE={mode}'], d/'configure.log')
        run(['cmake','--build',str(a.build),'-j8'], d/'build.log')
        with (d/'symbols.txt').open('w') as f:
            subprocess.run(['llvm-nm','-n',str(a.build/'gba/sm.elf')], stdout=f, check=True)
        symbols[name] = syms(d/'symbols.txt')
        (d/'rom.sha256').write_text(hashlib.sha256((a.build/'sm.gba').read_bytes()).hexdigest()+'\n')
        run([str(a.smrun),str(a.build/'sm.gba'),str(a.frames),'',str(d)+'/'], d/'run.log', env)
        log = (d/'run.log').read_text()
        if 'scenario: failed ' in log or 'scenario: aborted ' in log:
            raise RuntimeError(f'{name}: scenario assertion failed; inspect run.log')
        if 'scenario: all done' not in log:
            raise RuntimeError(f'{name}: scenarios did not finish; inspect run.log')
    files = {n: {x.name for x in (a.output/n).glob('*.png')} for n in symbols}
    if not files['visible'] or any(v != files['visible'] for v in files.values()):
        raise RuntimeError('Missing or mismatched screenshots; inspect run logs')
    failures = []
    for name in ('hidden', 'toggle'):
        for shot in sorted(files['visible']):
            base, other = a.output/'visible'/shot, a.output/name/shot
            bp, op = str(base.with_suffix('')), str(other.with_suffix(''))
            bs, osy = symbols['visible'], symbols[name]
            def val(prefix, table, key, size=1):
                return read_var(prefix, table[key], size)
            # Compare matching game states, not just similarly numbered pictures.
            for offset in (0x998, 0x79b, 0xaf6, 0xafa, 0x911, 0x915):
                if read_var(bp, bs['g_ram']+offset, 2) != read_var(op, osy['g_ram']+offset, 2):
                    failures.append([name, shot, f'game state differs at {offset:x}'])
            by = val(bp, bs, 'y_offset', 4) - 8*val(bp, bs, 'hud_hidden')
            oy = val(op, osy, 'y_offset', 4) - 8*val(op, osy, 'hud_hidden')
            if by != oy:
                failures.append([name, shot, f'camera differs: {by} vs {oy}'])
            start = 24 if val(bp, bs, 'hud') or val(op, osy, 'hud') else 0
            count = compare(base, other, start, other.with_name('diff-'+shot))
            if count:
                failures.append([name, shot, f'{count} changed pixels below row {start}'])
    if a.goldens:
        for shot in sorted(files['hidden']):
            golden = a.goldens/shot
            if not golden.exists():
                failures.append(['golden', shot, 'missing reviewed reference'])
            elif compare(golden, a.output/'hidden'/shot, 0, a.output/('golden-diff-'+shot)):
                failures.append(['golden', shot, 'full-frame reference mismatch'])
    report = dict(scenarios=a.scenarios, shots=len(files['visible']), failures=failures,
                  goldens_checked=bool(a.goldens))
    (a.output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(f"{report['shots']} paired shots; {len(failures)} failures; artifacts: {a.output}")
    raise SystemExit(bool(failures))

if __name__ == '__main__':
    main()
