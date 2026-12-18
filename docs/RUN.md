# 运行与验收

## 启动

```bash
cd model-3d-printer
pip install -r requirements.txt
./run.sh start     # 或 ./run.sh fg
```

`run.sh start` 会以 `GIT_SHA=$(git rev-parse HEAD)` 后台启动，PID/日志落在
`data/uvicorn.pid`、`data/uvicorn.log`，并打印访问地址；`./run.sh status|stop` 管理。

- 访问：<http://127.0.0.1:8765>
- 版本：`curl -s http://127.0.0.1:8765/api/version`（`version` 字段即交付提交 SHA；
  未设置 `GIT_SHA` 时自动读取 `git rev-parse HEAD`）

## 依赖

- Python 3.9+
- 本机 `camofox-browser`（MakerWorld 反爬）：`http://localhost:9377`，
  可用 `CAMOFOX_URL` / `CAMOFOX_USER` / `CAMOFOX_SESSION` 覆盖。

## 抓取模型库

```bash
# 启动抓取（后台线程）
curl -s -X POST http://127.0.0.1:8765/api/harvest \
  -H 'content-type: application/json' \
  -d '{"target_per_source": 60, "per_keyword": 30}'

# 轮询进度
curl -s http://127.0.0.1:8765/api/harvest/status

# 查看缓存统计（各站带颜色模型数）
curl -s http://127.0.0.1:8765/api/stats
```

## 验收自检

```bash
# 1. 版本接口
curl -s http://127.0.0.1:8765/api/version

# 2. 各站带颜色模型数（>= 50）
curl -s http://127.0.0.1:8765/api/stats

# 3. 4 卷耗材搜索：颜色数 > 4 的模型必须被过滤
curl -s -X POST http://127.0.0.1:8765/api/search \
  -H 'content-type: application/json' \
  -d '{"spools":[{"color":"#25252B"},{"color":"#F2F0EB"},{"color":"#C12E1F"},{"color":"#0066B3"}],"mode":"fit","max_delta_e":40,"sort":"easiest"}'

# 4. 每条结果的 url 必须能点回原站
```

## 数据缓存

- 位置：`data/cache.db`（SQLite，WAL）
- TTL：默认 7 天，`CACHE_TTL_SECONDS` 可调
- 重置：停止服务后删除 `data/cache.db` 再启动

## 单元测试

```bash
python3 -m unittest discover -s tests -v
```
