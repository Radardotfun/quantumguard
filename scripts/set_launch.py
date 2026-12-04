"""Fill QNTG_CONFIG in index.html.
Usage: python set_launch.py [--file index.html] [--ca ADDR] [--buy URL] [--x URL] [--tg URL]
Only the fields you pass are changed."""
import argparse, re, sys

B58 = re.compile(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$')
ap = argparse.ArgumentParser()
ap.add_argument('--file', default='index.html')
ap.add_argument('--ca'); ap.add_argument('--buy'); ap.add_argument('--x'); ap.add_argument('--tg')
a = ap.parse_args()

if a.ca and not B58.match(a.ca.strip()):
    sys.exit(f'Not a Solana address: {a.ca!r}')
for name in ('buy', 'x', 'tg'):
    v = getattr(a, name)
    if v and not v.startswith('https://'):
        sys.exit(f'--{name} must start with https://')
    if v and ("'" in v or '\\' in v):
        sys.exit(f'--{name} contains an invalid character')

s = open(a.file, encoding='utf-8').read()
fields = {'contract': a.ca, 'buyUrl': a.buy, 'x': a.x, 'telegram': a.tg}
for key, val in fields.items():
    if val is None: continue
    s, n = re.subn(rf"(\n  {key}: )'[^']*'", lambda m: f"{m.group(1)}'{val.strip()}'", s, count=1)
    if n != 1: sys.exit(f'Could not find {key} in QNTG_CONFIG')
    print(f'{key} = {val.strip()}')
open(a.file, 'w', encoding='utf-8').write(s)
