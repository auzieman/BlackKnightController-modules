#!/usr/bin/env python3
"""Port Monkey probe: ask the BlackKnight Relay (local llama.cpp) to triage failed Tabor ladder builds.

  probe.py [--relay URL] [--host tabor-r730-build] [--say] SRC [SRC ...]

For each source it pulls state/logs/<src>.log from the R730 ladder, cuts an excerpt (the first hard error with
the lines that led to it, plus the log tail), and asks the relay for a diagnosis, a failure class and a proposed
ladder adaptation (adapt/<src>.{profiles,patch,env,control}). Proposals are drafts: Claude/Codex review and apply,
nothing is written to the ladder. Results go to OUT/<src>.md. With --say, the model's one-line summary is spoken
in the llama's voice (friday-voice persona unclebob) through ~/Projects/Friday/astra.
"""
import argparse, json, re, subprocess, sys, time, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('sources', nargs='+')
ap.add_argument('--relay', default='http://127.0.0.1:18180')
ap.add_argument('--host', default='tabor-r730-build')
ap.add_argument('--logs', default='/srv/build/ladder/state/logs')
ap.add_argument('--out', default='/tmp/port-monkey')
ap.add_argument('--say', action='store_true')
a = ap.parse_args()

HARD = re.compile(r'(error:|Error \d+|FAILED:|fatal |fatal:|undefined reference|cannot find -l|No such file or directory'
                  r'|Killed signal|Segmentation fault|Traceback \(most recent|Unable to correct problems|unmet dependencies)')
NOISE = re.compile(r'-Werror|error\.[ch]|errors?\.o\b|liberror|--error|gerror|_error\b')

SYSTEM = """You are Port Monkey, triaging failed Debian source builds for Tabor: Debian trixie on powerpcspe
(32-bit big-endian PowerPC e500v2 with the SPE unit; no classic FPU, no AltiVec). Builds run natively under QEMU
user emulation (sbuild-like, dpkg-buildpackage -B), so failures can be real port bugs, 32-bit/big-endian bugs,
missing SPE support, emulation glitches, memory limits (3 GB per compiler), or test-suite failures.
Fixes are ladder adaptations, smallest first: adapt/SRC.profiles (Debian build profiles, e.g. nocheck),
adapt/SRC.env (environment, e.g. DEB_BUILD_OPTIONS or DEB_CFLAGS_APPEND), adapt/SRC.control (Build-Depends edits),
adapt/SRC.patch (quilt patch, last resort). Prefer build options over patching. Never disable a feature without
saying what is lost.
Answer in exactly this form:
DIAGNOSIS: <1-3 sentences naming the failing step and the cause, quoting the decisive log line>
CLASS: <one of: port-bug, 32bit-or-endian, spe-fpu, missing-dep, test-failure, oom-or-timeout, qemu-glitch, toolchain, packaging, unknown>
FIX: <adapt/SRC.ext file name and its full content, or 'needs a human' with what to look at>
CONFIDENCE: <low|medium|high>
SAY: <one short spoken line summarising it, as a laid-back old cowboy ranch hand; no file paths>"""


def excerpt(text, before=12, after=14, tail=12, windows=3, width=220, cap=6000):
    # The relay's backend has an 8K context: an excerpt that overflows gets chunk-summarized and the decisive
    # traceback can be lost (libgweather4, 2026-12-11). Keep short windows around the first distinct hard errors,
    # clip compiler command lines, and stay under the cap so the model reads it whole.
    lines = text.split('\n')
    hits = [i for i, l in enumerate(lines) if HARD.search(l) and not NOISE.search(l)]
    keep, starts = set(range(max(0, len(lines) - tail), len(lines))), []
    for h in hits:
        if len(starts) == windows: break
        if starts and h < starts[-1] + after: continue
        starts.append(h); keep |= set(range(max(0, h - before), min(len(lines), h + after)))
    out, last = [], -2
    for i in sorted(keep):
        if i != last + 1:
            out.append(f'[... line {i + 1} ...]')
        l = lines[i]
        out.append(l if len(l) <= width else l[:width] + f' [...{len(l) - width} chars]'); last = i
    s = '\n'.join(out)
    return (s if len(s) <= cap else s[:cap // 2] + '\n[...]\n' + s[-cap // 2:]), len(lines), (hits[0] + 1 if hits else None)


def ask(src, text):
    body = {'model': 'r730-agent', 'temperature': 0.2, 'max_tokens': 900, 'stream': False,
            'messages': [{'role': 'system', 'content': SYSTEM},
                         {'role': 'user', 'content': f'Source package: {src}\nBuild log excerpt:\n{text}'}]}
    req = urllib.request.Request(a.relay + '/v1/chat/completions', json.dumps(body).encode(),
                                 {'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        msg = json.load(r)['choices'][0]['message']
    return (msg.get('content') or '').strip(), time.time() - t0


out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
for src in a.sources:
    log = subprocess.run(['ssh', a.host, f'cat {a.logs}/{src}.log'], capture_output=True, text=True, errors='replace').stdout
    if not log:
        print(f'{src}: no log'); continue
    ex, n, first = excerpt(log)
    answer, secs = ask(src, ex)
    (out / f'{src}.md').write_text(f'# {src}\n\nlog: {n} lines, first hard error at line {first}; '
                                   f'excerpt {len(ex)} chars; relay {secs:.0f}s\n\n{answer}\n')
    print(f'=== {src} ({secs:.0f}s, first error line {first})\n{answer}\n', flush=True)
    say = re.search(r'^SAY:\s*(.+)$', answer, re.M)
    if a.say and say:
        subprocess.run([str(Path.home() / 'Projects/Friday/astra'), '--say', say.group(1).strip(), '--tts-voice', 'unclebob'],
                       cwd=Path.home() / 'Projects/Friday', capture_output=True, timeout=120)
