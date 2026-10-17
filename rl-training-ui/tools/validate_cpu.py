import argparse, ast, json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
p = argparse.ArgumentParser()
p.add_argument('--output-dir', required=True)
p.add_argument('--contracts')
p.add_argument('--fixtures')
a = p.parse_args()
out = Path(a.output_dir).resolve()
if out == ROOT or ROOT in out.parents:
    p.error('验证输出必须放在工作区外，例如新建 /tmp 目录')
out.mkdir(parents=True, exist_ok=True)
for file in ROOT.rglob('*.py'):
    ast.parse(file.read_text(), filename=str(file))
result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover(str(ROOT / 'tests')))
(out / 'cpu-result.json').write_text(json.dumps({'tests': result.testsRun, 'passed': result.wasSuccessful()}, indent=2))
sys.exit(0 if result.wasSuccessful() else 1)
