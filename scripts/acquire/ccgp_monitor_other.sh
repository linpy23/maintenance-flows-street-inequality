#!/bin/bash
# 监控前序 agent 遗留采集进程（PID 31072, scripts/acquire/ccgp_full_collector.py）
# 每 60s 记录：进程存活、日志进度、封禁事件；进程消失或跑完 867/867 或超过 3 小时后退出
LOG="data/raw/cn/ccgp/detail_results/_monitor_other.log"

D="data/raw/cn/ccgp"

END=0
for i in $(seq 1 180); do
  ALIVE=$(tasklist //FI "PID eq 31072" //FO CSV 2>/dev/null | grep -c 31072)
  PROG=$(tail -c 300 "$D/ccgp_full_log.txt" | grep -o '详情 [0-9]*/867' | tail -1)
  BLK=$(grep -c "频繁访问" "$D/ccgp_full_log.txt" 2>/dev/null)
  echo "$(date '+%H:%M:%S') alive=$ALIVE prog=$PROG blocks=$BLK" >> "$LOG"
  if [ "$ALIVE" = "0" ]; then END=1; break; fi
  case "$PROG" in 867/867) END=1; break;; esac
  sleep 60
done
echo "$(date '+%H:%M:%S') monitor exit reason: done-flag=$END" >> "$LOG"
