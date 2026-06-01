# SIFF Scheduler

用于从排片 CSV 生成上海国际电影节多日观影方案的 Python CLI。

## 环境

```bash
/opt/homebrew/bin/python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 2025 基本流程

```bash
.venv/bin/python -m siff_scheduler init-db --db data/local/siff.sqlite
.venv/bin/python -m siff_scheduler import-venues data/source/theatre-list.md --db data/local/siff.sqlite
.venv/bin/python -m siff_scheduler import-screenings data/source/2025/2025schedule.csv --year 2025 --db data/local/siff.sqlite
.venv/bin/python -m siff_scheduler create-plan data/source/2025/2025target.md --name 2025-target --max-per-day 4 --db data/local/siff.sqlite
.venv/bin/python -m siff_scheduler export-transfer-pairs --plan 2025-target --gap-min 90 --out data/generated/2025-target-transfer-pairs.csv --db data/local/siff.sqlite
```

换乘 CSV 的字段格式：

```text
venue_a,venue_b,mode,typical_min,safe_min,reliability,route_summary,source,notes,last_verified_at
```

也可以用高德 Web Service 自动补交通信息，并通过 `--import-db` 直接落库到 SQLite：

```bash
AMAP_KEY=your-web-service-key \
  .venv/bin/python -m siff_scheduler fill-transfer-routes \
  data/generated/2025-target-transfer-pairs.csv \
  --out data/generated/2025-target-transfers.csv \
  --import-db \
  --db data/local/siff.sqlite
```

如果只想补影院的高德 POI 坐标，不重查交通路线：

```bash
AMAP_KEY=your-web-service-key \
  .venv/bin/python -m siff_scheduler fill-venue-locations \
  --db data/local/siff.sqlite
```

默认情况下，高德公交路线请求不会发送固定出发 `date` 或 `time`，生成的是基准路线估计。要让出发窗口明确，可以指定日期和时间：

```bash
AMAP_KEY=your-web-service-key \
  .venv/bin/python -m siff_scheduler fill-transfer-routes \
  data/generated/2025-target-transfer-pairs.csv \
  --out data/generated/2025-target-transfers.csv \
  --route-date 2026-06-14 \
  --route-time 17:30 \
  --import-db \
  --db data/local/siff.sqlite
```

其中 `--out` 会保留一份 CSV 审计文件，`--import-db` 会把同一批交通信息写入 `data/local/siff.sqlite` 的 `transfers` 表。求解时以数据库里的 `transfers` 表为准。

然后生成和查看方案：

```bash
.venv/bin/python -m siff_scheduler solve --plan 2025-target --top-k 5 --db data/local/siff.sqlite
.venv/bin/python -m siff_scheduler show-itinerary --plan 2025-target --rank 1 --format markdown --db data/local/siff.sqlite
```

如果要保持公共交通规则，但允许个别紧张换乘段打车，可以用 `--taxi-pairs` 指定影院对：

```bash
.venv/bin/python -m siff_scheduler solve \
  --plan 2025-target \
  --profile aggressive \
  --modes metro,mixed,walk \
  --taxi-pairs '沪北电影院:上海影城SHO;黄浦剧场:上海百丽宫影城（万象城店）' \
  --db data/local/siff.sqlite
```

如果没有导入跨影院交通信息，求解器会保持保守，只使用同影院换场。

## 测试

```bash
.venv/bin/python -m pytest
```
