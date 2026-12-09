#!/usr/bin/env bash
# 复用已完成的 database.db（3725 matches），直接跑 mapper → 检查注册率 → 训练
set -uo pipefail
LOG=/root/autodl-tmp/continue_recon.log
log() { echo "[cont] $*"; }

exec 9>/root/autodl-tmp/.cont.lock
if ! flock -n 9 2>/dev/null; then
  log "另一个实例在运行，退出"
  exit 0
fi

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs
unset http_proxy && unset https_proxy
export QT_QPA_PLATFORM=offscreen

GS=/root/autodl-tmp/gaussian-splatting
DATA=$GS/data/pipa
DB=$DATA/distorted/database.db
DSPARSE=$DATA/distorted/sparse
SPARSE=$DATA/sparse

log "0/4 确认 database.db"
python - "$DB" <<'PY' >> "$LOG" 2>&1
import sqlite3, sys
c=sqlite3.connect(sys.argv[1])
print('images', c.execute('select count(*) from images').fetchone()[0])
print('matches', c.execute('select count(*) from matches').fetchone()[0])
PY

log "1/4 COLMAP mapper 三角化"
rm -rf "$DSPARSE"
mkdir -p "$DSPARSE"
QT_QPA_PLATFORM=offscreen colmap mapper \
  --database_path "$DB" \
  --image_path "$DATA/input" \
  --output_path "$DSPARSE" \
  --Mapper.ba_global_function_tolerance 0.000001 >> "$LOG" 2>&1
log "mapper 退出码: $?"

log "2/4 注册率检查"
# 找出最大模型（mapper 可能生成多个模型子目录，取图片最多的）
MODEL=$(find "$DSPARSE" -mindepth 1 -maxdepth 1 -type d | head -1)
log "模型目录: $MODEL"
QT_QPA_PLATFORM=offscreen colmap model_analyzer --path "$MODEL" >> "$LOG" 2>&1
REG=$(grep -io "Registered images: [0-9]*" "$LOG" | tail -1 | grep -o "[0-9]*")
log "注册图片数: ${REG:-未知}/100"

if [ -n "$REG" ] && [ "$REG" -lt 70 ] 2>/dev/null; then
  log "注册率低于 70%，停止训练"
  echo "STOP_LOW_REG" > /root/autodl-tmp/cont_status.code
  exit 0
fi

log "3/4 转换稀疏模型格式（colmap → 3DGS）"
python "$GS/convert.py" -s "$DATA" --skip_matching >> "$LOG" 2>&1
log "convert 退出码: $?"

log "4/4 训练"
python "$GS/train.py" -s "$DATA" -m "$DATA/output" >> "$LOG" 2>&1
RC=$?
if [ "$RC" -eq 0 ]; then
  echo "SUCCESS" > /root/autodl-tmp/cont_status.code
  log "产出: $DATA/output/point_cloud/iteration_30000/point_cloud.ply"
else
  echo "TRAIN_FAIL" > /root/autodl-tmp/cont_status.code
fi
