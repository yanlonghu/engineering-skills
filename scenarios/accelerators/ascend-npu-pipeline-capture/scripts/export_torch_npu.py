#!/usr/bin/env python3
"""Export saved Torch-NPU profiler directories in the matching runtime."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Profiler run or parent of *_ascend_pt directories')
    parser.add_argument('--force', action='store_true', help='Reanalyze an already exported directory')
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error(f'Not a directory: {args.root}')
    runs = [args.root] if args.root.name.endswith('_ascend_pt') else sorted(
        path for path in args.root.rglob('*_ascend_pt') if path.is_dir())
    if not runs:
        parser.error('No *_ascend_pt directories found')
    import torch_npu

    for run in runs:
        output = run / 'ASCEND_PROFILER_OUTPUT'
        expected = [output / name for name in ('trace_view.json', 'kernel_details.csv')]
        if args.force or not all(path.is_file() and path.stat().st_size for path in expected):
            torch_npu.profiler.profiler.analyse(str(run))
        if not all(path.is_file() and path.stat().st_size for path in expected):
            raise RuntimeError(f'Missing trace_view.json or kernel_details.csv in {output}')
        print(output, flush=True)


if __name__ == '__main__':
    main()
