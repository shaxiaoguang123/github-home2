#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p frontend/public/vendor
if [[ -f frontend/node_modules/react/umd/react.production.min.js ]]; then
  cp frontend/node_modules/react/umd/react.production.min.js frontend/public/vendor/react.js
  cp frontend/node_modules/react-dom/umd/react-dom.production.min.js frontend/public/vendor/react-dom.js
else
  python3 - <<'PY'
from pathlib import Path
import shutil,importlib.util
spec=importlib.util.find_spec('nbclassic')
if not spec:raise SystemExit('React UMD is not available. Run npm install in frontend when connected.')
root=Path(spec.origin).parent/'static/components'
for name in ['react','react-dom']:
 src=root/name/'umd'/f'{name}.production.min.js'
 if not src.exists():raise SystemExit(f'Missing React asset: {src}')
 shutil.copy2(src,Path('frontend/public/vendor')/(name+'.js'))
PY
fi
