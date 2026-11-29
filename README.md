> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 播客广告位推荐

媒介排期员通过广告投放单核对候选。听众偏差、节奏预算、档期与竞品隔离。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m podslots.cli search primary
```

本地端口为 `18206`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。通过接口或 CLI 使用。

```sh
docker compose exec -T app python -m podslots.cli cases
docker compose exec -T app python -m podslots.cli search exception
docker compose exec -T app python -m podslots.cli evaluate --cutoff 5
```

撤档改签（本地虚拟环境执行，确认台账写入 `--store` 目录）：

```sh
.venv/bin/python -m podslots.cli confirm 请求.json --store 确认台账目录
.venv/bin/python -m podslots.cli rebook  请求.json --store 确认台账目录
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m podslots.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `brief_parser` | `/api/v1/brief_parser` |
| `episode_inventory` | `/api/v1/episode_inventory` |
| `audience_overlap` | `/api/v1/audience_overlap` |
| `sponsor_exclusion` | `/api/v1/sponsor_exclusion` |
| `campaign_pacing` | `/api/v1/campaign_pacing` |
| `placement_audit` | `/api/v1/placement_audit` |
| `rebooking` | `/api/v1/rebooking` |
