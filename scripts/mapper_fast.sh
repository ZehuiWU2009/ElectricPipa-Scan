#!/usr/bin/env bash
# 快速 mapper：只建一个模型，限制 BA 迭代，避免病态数据下无限重试
set -uo pipefail
LOG=/root/autodl-tmp/mapper_fast.log
log() { echo "[mf] $*"; }

exec 9>/root/autodl-tmp/.mf.lock
if ! flock -n 9 2>/dev/null; then
  log "另一个实例在运行，退出"
  exit 0
fi

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs
export QT_QPA_PLATFORM=offscreen

GS=/root/autodl-tmp/gaussian-splatting
DATA=$GS/data/pipa
DB=$DATA/distorted/database.db
DSPARSE=$DATA/distorted/sparse

log "0/3 停掉旧 mapper"
pkill -9 -f 'colmap mapper' 2>/dev/null
pkill -9 -f 'continue_recon.sh' 2>/dev/null
sleep 2

log "1/3 清理旧 sparse"
rm -rf "$DSPARSE"
mkdir -p "$DSPARSE"

log "2/3 mapper（单模型 + BA 上限 20 + 提高最小匹配内点）"
timeout 600 colmap mapper \
  --database_path "$DB" \
  --image_path "$DATA/input" \
  --output_path "$DSPARSE" \
  --Mapper.multiple_models 0 \
  --Mapper.ba_global_max_num_iterations 10 \
  --Mapper.ba_local_max_num_iterations 10 \
  --Mapper.min_num_matches 15 \
  --Mapper.ba_global_function_tolerance 0.001 >> "$LOG" 2>&1
log "mapper 退出码: $?"

log "3/3 检查模型"
for m in "$DSPARSE"/*/; do
  [ -d "$m" ] || continue
  log "模型: $m"
  colmap model_analyzer --path "$m" 2>/dev/null | grep -iE 'Registered images|mean track length' | head -3 >> "$LOG" 2>&1
done
echo "0" > /root/autodl-tmp/mf_done.code
log "MF_DONE"
