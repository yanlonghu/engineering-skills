#!/usr/bin/env python3
"""Trace a GM bias load through Select scratch writes to the first matching VADD.

Run on one completed AIV instr_log.dump. Address ranges come from the caller's
compiled kernel and matching CANN headers. This is a targeted diagnostic, not a
general UB race detector. It does not infer operand widths or model aliasing
through other instructions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

LINE = re.compile(r'\[(\d+)\].*?\(PC:\s*(0x[\da-fA-F]+)\)\s+(MTE2|VEC)\s*:\s*\(Binary:[^)]*\)\s+(\w+)\s+(.*)')
REG = re.compile(r'\b(X[DNM]):X\d+=(0x[\da-fA-F]+|\d+)\b')


def scan(path, bias, bias_bytes, scratch, scratch_bytes):
    digest = hashlib.sha256()
    pending = None
    intervals = []
    writes = []
    masks = []
    last_mask = None
    with path.open('rb') as raw:
        for lineno, line in enumerate(raw, 1):
            digest.update(line)
            text = line.decode(errors='replace').strip()
            match = LINE.search(text)
            if not match:
                continue
            tick, pc, pipe, op, args = match.groups()
            reg = {k: int(v, 0) for k, v in REG.findall(args)}
            event = dict(line=lineno, tick=int(tick), pc=pc, instruction=text)
            if op == 'MOVEMASK' and 'Pos:0' in args:
                last_mask = event
            if op == 'MOV_OUT_TO_UB' and pipe == 'MTE2' and reg.get('XD') == bias:
                if pending:
                    raise ValueError('Another matching DMA preceded VADD. Check the lane and address.')
                pending = dict(load=event, writes=[], mask_reads=[], selects=[])
            if op == 'MOVEV' and reg.get('XD') == scratch:
                event['previous_mask'] = last_mask
                writes.append(event)
                if pending:
                    pending['writes'].append(event)
            if op == 'VMOVMASK_XN' and reg.get('XN') == scratch:
                masks.append(event)
                if pending:
                    pending['mask_reads'].append(event)
            if pending and op == 'VSEL':
                pending['selects'].append(event)
            if pending and op == 'VADD' and reg.get('XM') == bias:
                pending['consume'] = event
                if pending['load']['tick'] > event['tick']:
                    raise ValueError('Non-monotonic completion times. Check the source trace.')
                intervals.append(pending)
                pending = None
    if pending or not intervals:
        raise ValueError('Incomplete MOV_OUT_TO_UB to VADD chain. Check the dump, lane and address.')
    overlap = max(0, min(bias + bias_bytes, scratch + scratch_bytes) - max(bias, scratch))
    return dict(dump=str(path), sha256=digest.hexdigest(), bias=hex(bias), bias_bytes=bias_bytes,
                scratch=hex(scratch), scratch_bytes=scratch_bytes, overlap_bytes=overlap,
                scratch_writes=len(writes), scratch_mask_reads=len(masks),
                suspect_windows=[i+1 for i, item in enumerate(intervals) if overlap and item['writes']],
                windows=intervals)


def number(text):
    return int(text, 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dump', type=Path)
    for flag in ('bias', 'bias-bytes', 'scratch', 'scratch-bytes'):
        parser.add_argument('--'+flag, type=number, required=True)
    args = parser.parse_args()
    if min(args.bias, args.scratch) < 0 or min(args.bias_bytes, args.scratch_bytes) < 1:
        parser.error('Addresses must be nonnegative and lengths must be positive.')
    print(json.dumps(scan(args.dump, args.bias, args.bias_bytes, args.scratch, args.scratch_bytes), indent=2))
