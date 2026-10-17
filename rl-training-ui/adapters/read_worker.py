"""CPU read-only RPC worker. Reuse imports and incremental event readers."""
import contextlib
import atexit
import io
import json
import runpy
import sys
import traceback
from collections import OrderedDict
from pathlib import Path

SCRIPT = sys.argv[1]
if SCRIPT not in ('catalog_probe.py', 'log_probe.py', 'model_probe.py'):
    raise ValueError('不支持的只读适配器')
readers = OrderedDict()
def close_readers():
    for reader in readers.values():
        if hasattr(reader, 'close'):
            reader.close()
atexit.register(close_readers)
for line in sys.stdin:
    try:
        request = json.loads(line)
        sys.argv = [SCRIPT, *request['arguments']]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            runpy.run_path(str(Path(__file__).with_name(SCRIPT)),
                           init_globals={'READER_CACHE': readers}, run_name='__main__')
        data = json.loads(output.getvalue().rsplit('__RL_UI_JSON__', 1)[1])
        response = {'data': data}
    except (Exception, SystemExit) as exc:
        traceback.print_exc(file=sys.stderr)
        response = {'error': str(exc)[:1800]}
    print('__RL_UI_JSON__' + json.dumps(response, ensure_ascii=False, allow_nan=False), flush=True)
