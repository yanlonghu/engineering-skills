"""Check one dav_c220 SyncAll wait across a completed CAModel 1:2 MIX dump."""
import argparse
import json
import math
from pathlib import Path
import re

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def tick(line):
    match = re.search(r'\[(\d+)\]\s+\(PC:', line)
    require(match, f'unknown timestamp format: {line}')
    return int(match[1])

def pc(line):
    return int(line.split('PC: ')[1].split(')')[0], 16)

def read_dump(folder, name, kind='instr_log'):
    path = folder / f'{name}.{kind}.dump'
    lines = path.read_text().splitlines()
    if kind == 'instr_log':
        require(sum(bool(re.search(r'\bEND\s*$', s)) for s in lines) == 1, f'incomplete {path}')
    return lines

def lookup(records, op, suffix):
    operand = re.compile(re.escape(suffix) + r'(?=,|\s|$)')
    return [s for s in records if f' {op} ' in s and operand.search(s)]

def analyze(folder, groups, target, scale, trace_block=0):
    raw = folder / 'dump'
    base = int((raw/'pc_start_addr.txt').read_text().strip(), 16)
    require(0 <= trace_block < groups, 'trace block outside MIX launch')
    require(math.isfinite(scale) and scale > 0, 'invalid tick rate')
    # read_dump checks each required lane. Unused physical groups can have empty logs.
    for path in raw.glob('core*.instr*log.dump'):
        lane = re.fullmatch(r'core(\d+)\.(cubecore0|veccore[01])\.instr(_popped)?_log\.dump', path.name)
        require(lane, f'unexpected MIX layout: {path.name}')
        if int(lane[1]) >= groups:
            require(path.stat().st_size == 0, f'unexpected active group: {path.name}')
    trace = json.loads((folder/'simulator/trace.json').read_text())['traceEvents']
    waits = [e for e in trace if e.get('pid') == f'core{trace_block}.cubecore0' and e.get('name') == 'WAIT_FLAG_DEVI'
             and int(e['args']['pc_addr'],16) == target and re.match(r'UIMM:0xb(?=,|\s|$)', e['args']['detail'])]
    require(len(waits) == 1, 'select one wait PC executed once per group')
    rows = []
    for g in range(groups):
        lane = f'core{g}.cubecore0'
        completed = read_dump(raw,lane)
        issued = read_dump(raw,lane,'instr_popped_log')
        def wait_time(records):
            lines = [s for s in lookup(records,'WAIT_FLAG_DEVI','UIMM:0xb') if pc(s)==target]
            require(len(lines)==1, f'expected a unique AIC wait on {lane}')
            return tick(lines[0])
        t0, t1 = wait_time(issued), wait_time(completed)
        # The FIXP publication may retire slightly after the wait was issued.
        signals = [tick(s) for s in lookup(completed,'SET_CROSS_CORE','=0xb01') if tick(s)<=t1]
        require(signals and 0 <= t0 <= t1, f'missing AIC publication or invalid wait on {lane}')
        ready = max(signals)
        vectors = []
        for i in (0,1):
            vec = read_dump(raw,f'core{g}.veccore{i}')
            published = [tick(s) for s in lookup(vec,'SET_CROSS_CORE','=0xc21') if tick(s)<=ready]
            released = [tick(s) for s in lookup(vec,'WAIT_FLAG_DEVI','UIMM:0xd') if tick(s)>=t1]
            require(published and released, f'missing AIV notification in group {g} lane {i}')
            vectors.append((max(published),min(released)))
        rows.append(dict(block=g, aiv_ready=[x for x,_ in vectors], aic_ready=ready,
                         wait_begin=t0,wait_end=t1,aiv_released=[y for _,y in vectors],
                         wait_us=round((t1-t0)/scale,3)))
    require(max(r['aic_ready'] for r in rows)<=min(r['wait_end'] for r in rows),
            'different barrier generations or mismatched clocks')
    reference = rows[trace_block]
    require(abs(reference['wait_us'] - waits[0]['dur']) < .003 and
            abs(reference['wait_begin'] / scale - waits[0]['ts']) < .003, 'tick scale disagrees with trace')
    last = max(r['aic_ready'] for r in rows)
    return dict(pc=hex(target),text_offset=hex(target-base),ticks_per_us=scale,
                last_blocks=[r['block'] for r in rows if r['aic_ready']==last],groups=rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('opprof',type=Path,help='directory containing dump/ and simulator/')
    parser.add_argument('--groups',required=True,type=int)
    parser.add_argument('--trace-block', type=int, default=0, help='Cube block exported in trace.json')
    parser.add_argument('--pc',required=True,type=lambda s:int(s,0),help='absolute Cube WAIT_FLAG_DEVI PC from trace.json')
    parser.add_argument('--ticks-per-us',required=True,type=float)
    args=parser.parse_args()
    require(args.groups>0 and args.ticks_per_us>0, 'invalid group count or tick rate')
    print(json.dumps(analyze(args.opprof,args.groups,args.pc,args.ticks_per_us,args.trace_block),indent=2))
