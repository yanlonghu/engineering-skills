#!/usr/bin/env python3
"""Convert captured device-counter slots to a single-call Chrome Trace."""
import argparse
import gzip
import json
import math
from pathlib import Path

INSIGHT_COLORS = {
    'read': 'rail_load', 'write': 'good', 'comm': 'bad', 'wait': 'generic_work',
    'wait_stage': 'generic_work', 'mmad': 'thread_state_running',
    'vector': 'thread_state_running', 'cube_stage': 'thread_state_running',
    'vector_stage': 'thread_state_running', 'mixed_write': 'rail_response',
}


def read_json(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8'))


def get_tick(matrix, row, slot):
    if type(row) is not int or row < 0 or type(slot) is not int or slot < 0:
        raise ValueError(f'Invalid row/slot: {row}, {slot}')
    if row >= len(matrix) or slot >= len(matrix[row]):
        raise ValueError(f'Row/slot outside captured data: {row}, {slot}')
    tick = matrix[row][slot]
    if type(tick) is not int or tick < 0:
        raise ValueError(f'Expected a nonnegative integer raw tick: {row}, {slot}')
    return tick


def trace(matrix, mapping, rate, source):
    origin_slot = mapping.get('origin', 0)
    starts = [get_tick(matrix, row, origin_slot) for row in range(len(matrix))]
    active = [tick for tick in starts if tick > 0]
    if not active:
        raise ValueError(f'No measured timestamps at origin slot {origin_slot}')
    origin = min(active)
    process = {'name': 'process_name', 'ph': 'M', 'pid': 1, 'args': {'name': mapping['title']}}
    events = [process]
    lanes = list(dict.fromkeys([*mapping.get('lanes', []), *(item['lane'] for item in mapping['events'])]))
    for index, lane in enumerate(lanes, start=1):
        events.append({'name': 'thread_name', 'ph': 'M', 'pid': 1, 'tid': index, 'args': {'name': lane}})
        events.append({'name': 'thread_sort_index', 'ph': 'M', 'pid': 1, 'tid': index, 'args': {'sort_index': index}})
    missing = []
    for item in mapping['events']:
        row = item['row']
        timing = item.keys() & {'at', 'start', 'end'}
        if timing not in ({'at'}, {'start', 'end'}):
            raise ValueError(f'Use either at or start and end for {item["name"]}')
        marker = 'at' in item
        slots = [item['at']] if marker else [item['start'], item['end']]
        ticks = [get_tick(matrix, row, slot) for slot in slots]
        if 0 in ticks:
            if item.get('required'):
                raise ValueError(f'Missing required marker {item["name"]} at row {row}, slots {slots}')
            missing.append(item['name'])
            continue
        if not starts[row]:
            raise ValueError(f'Missing origin slot {origin_slot} for active row {row}')
        if min(ticks) < starts[row] or ticks != sorted(ticks):
            raise ValueError(f'Invalid timestamp order for {item["name"]}: {ticks}')
        event = {
            'name': item['name'], 'cat': item['kind'], 'ph': 'i' if marker else 'X', 'pid': 1,
            'tid': lanes.index(item['lane']) + 1, 'ts': (ticks[0] - origin) / rate,
            'args': {'row': row, 'slots': slots, 'raw_ticks': ticks, 'kind': item['kind'],
                     **({'measurement': item['measurement']} if 'measurement' in item else {})},
        }
        if marker:
            event['s'] = 't'
        else:
            event['dur'] = (ticks[1] - ticks[0]) / rate
        events.append(event)
    if not any(event['ph'] != 'M' for event in events):
        raise ValueError('No measured events. Check mapping, sample and active slots.')
    return {
        'traceEvents': events, 'displayTimeUnit': 'ns',
        'metadata': {'source': source, 'ticks_per_us': rate, 'origin_tick': origin, 'missing_optional': missing},
    }


def mindstudio_trace(result):
    """Export the event-array form consumed by MindStudio's Timeline importer."""
    output = []
    for event in result['traceEvents']:
        item = dict(event)
        if item['ph'] == 'M':
            item.setdefault('tid', 0)
        else:
            color = INSIGHT_COLORS.get(item['cat'])
            if color:
                item['cname'] = color
            item['args'] = {**item['args'], 'ticks_per_us': result['metadata']['ticks_per_us']}
        output.append(item)
    return output


def restrict_window(result, window):
    """Clip display edges while keeping each event's measured timestamps."""
    start, end = window
    events = []
    for item in result['traceEvents']:
        if item['ph'] == 'M':
            events.append(item)
        elif item['ph'] == 'i':
            if start <= item['ts'] <= end:
                events.append(item)
        else:
            real_start = item['ts']
            real_end = real_start + item['dur']
            left, right = max(real_start,start), min(real_end,end)
            if right <= left:
                continue
            if left != real_start or right != real_end:
                detail = {**item['args'], 'measured_start_us':real_start, 'measured_duration_us':item['dur']}
                item = {**item, 'ts':left, 'dur':right-left, 'args':detail}
            events.append(item)
    return {**result, 'traceEvents':events, 'metadata':{**result['metadata'], 'display_window_us':window}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('mapping', type=Path)
    parser.add_argument('--operator', help='Key of the operator when capture is grouped by operator')
    parser.add_argument('--sample', type=int, help='Invocation index inside that operator (default: last)')
    parser.add_argument('--ticks-per-us', type=float, required=True, help='Calibrated device counter frequency')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--format', choices=('chrome','mindstudio'), default='chrome',
                        help='Chrome wrapper or MindStudio Timeline event array (trace.json)')
    parser.add_argument('--window-us', type=float, nargs=2, metavar=('START','END'),
                        help='Display a window relative to the recorded origin')
    args = parser.parse_args()
    if not math.isfinite(args.ticks_per_us) or args.ticks_per_us <= 0:
        parser.error('--ticks-per-us must be finite and positive')
    if args.window_us and (not all(map(math.isfinite,args.window_us)) or not 0 <= args.window_us[0] < args.window_us[1]):
        parser.error('--window-us needs finite increasing nonnegative bounds')
    if args.sample is not None and not args.operator:
        parser.error('--sample requires --operator')
    try:
        if args.output.exists() and any(args.output.samefile(p) for p in (args.capture, args.mapping)):
            parser.error('Output must be separate from capture and mapping')
        captured = read_json(args.capture)
        sample = None
        matrix = captured
        if args.operator:
            calls = captured[args.operator]
            sample = args.sample if args.sample is not None else -1
            matrix = calls[sample]
            if sample < 0:
                sample += len(calls)
        source = {'capture': str(args.capture), 'operator': args.operator, 'sample': sample}
        result = trace(matrix, read_json(args.mapping), args.ticks_per_us, source)
        if args.window_us:
            result = restrict_window(result, args.window_us)
            if not any(e['ph'] != 'M' for e in result['traceEvents']):
                parser.error('No measured events in --window-us')
        export = mindstudio_trace(result) if args.format == 'mindstudio' else result
        args.output.write_text(json.dumps(export, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        parser.error(str(error))
    measured = sum(e['ph'] != 'M' for e in result['traceEvents'])
    print(f'{measured} measured markers/spans; {len(result["metadata"]["missing_optional"])} optional entries absent.')


if __name__ == '__main__':
    main()
