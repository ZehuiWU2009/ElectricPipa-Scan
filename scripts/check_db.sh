#!/usr/bin/env bash
kill -9 96726 96972 96973 2>/dev/null
sleep 2
D=/root/autodl-tmp/gaussian-splatting/data/pipa/distorted
echo "=== db file ==="
ls -lh "$D/database.db" 2>/dev/null
source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs
python - "$D/database.db" <<'PY'
import sqlite3, sys
try:
    c=sqlite3.connect(sys.argv[1])
    for t in ['images','keypoints','matches','two_view_geometries']:
        try:
            print(t, c.execute('select count(*) from '+t).fetchone()[0])
        except Exception as e:
            print(t, 'ERR', e)
except Exception as e:
    print('DB_OPEN_FAIL', e)
PY
