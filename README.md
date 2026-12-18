# U1 耗材找模型（这批料能打什么）

输入你现在机器上装着的耗材（颜色 + 材料 + 卷数），直接得到 Printables / MakerWorld
里**能马上打**的多色模型列表：封面、标题、来源链接、用色数、色差得分、打印时长、
复杂度标签，并自动过滤掉用色数超过你卷数的模型，省掉换料。

> 与「AI 生成 3D 模型」互补：那条线是社区没有就自己造，这条线是社区已有的先榨干。

## 解决什么问题

换耗材麻烦。与其按关键词到处翻，不如告诉工具「我现在装着哪几卷料」，
让它反查「这批料能打什么」，并按省事程度排序。

## 适合谁

- 有一台多色打印机（Snapmaker U1 / 拓竹 AMS / Prusa MMU 等）的个人用户；
- 手里有一批固定耗材、想物尽其用的人；
- 想在打印前就知道「要几色、打多久、要不要支撑」的人。

## 快速开始

```bash
cd model-3d-printer
pip install -r requirements.txt
./run.sh start          # 后台启动并打印地址
# 打开 http://127.0.0.1:8765
# ./run.sh status       # 查看状态
# ./run.sh stop         # 停止
# ./run.sh fg           # 前台运行（Ctrl+C 停止）
```

> 服务会写 `data/uvicorn.pid` 与 `data/uvicorn.log`；请从**固定目录**启动
> （本仓库 checkout 路径），不要从会被清理的临时目录启动，否则进程还在、
> 代码被删，访问会 500 / 拒绝连接。

### 平台托管（推荐，跑完不会掉）

仓库根目录的 `.multica/environments.toml` 声明了 `u1-finder` 环境，由 Multica
守护进程托管：run 结束后继续运行、日志由守护进程保存、在 issue 侧栏
「Environments」里可直接打开/停止。

```bash
multica env start u1-finder    # 启动并打印访问地址
multica env list               # 查看运行中的环境
multica env stop u1-finder     # 停止
```

监听 `0.0.0.0`，因此本机 `http://localhost:<port>` 与 Tailscale 地址
`http://100.123.101.89:<port>` 都能打开；TTL 默认 168 小时。

**第一次使用**：先点左下角「抓取/刷新模型库」。它会把 Printables 与 MakerWorld
的模型详情（含颜色）抓进本地 SQLite 缓存；两个站各抓满约 60 条带颜色模型后自动停止。
之后搜索都是本地缓存，秒开。

> MakerWorld 有 Cloudflare 反爬，抓取通过本机 `camofox-browser`
> （默认 `http://localhost:9377`，可用环境变量 `CAMOFOX_URL` 覆盖）执行。
> 若该服务未启动，MakerWorld 数据源会拉不到，Printables 不受影响。

## 三个核心使用场景

1. **「我这几卷料能打什么」**：填入 4 卷耗材 → 得到跨站结果，按平均色差从低到高排序。
2. **「不想换料，就要能马上开打」**：打开「颜色数 ≤ 当前卷数」，模型用色超过卷数的全部过滤。
3. **「今晚想快速出个成品」**：排序切「最快打完」，配合时长上限滑块（如 4 小时）。

## 匹配规则

| 模式 | 含义 |
| --- | --- |
| 颜色数 ≤ 当前卷数（默认） | 模型用色数不超过你的卷数，多余卷数不参与 |
| 颜色数匹配 | 模型用色数正好等于你的卷数 |
| 色差相似 | 只用色差打分，不额外限制颜色数（仍不超过卷数） |

- **色差**：把模型调色板与你的卷做最优二分匹配（Hungarian），用 CIEDE2000 算
  平均 / 最大色差；色差越小越像。
- **硬过滤**：模型用色数 > 你的卷数 → 直接排除（`颜色数 > 4 的模型被正确过滤`）。
- **软约束**：打印时长上限、排除需要支撑。
- **排序**：最省事（平均色差）/ 最快打完（时长）/ 最像我想做的（最大色差）。

## 数据来源与「模型用色」怎么来

- **Printables**：公开 GraphQL（`searchPrints3` 搜索 + `print` 详情）。详情里没有
  公开的 filament 颜色字段，所以用**封面图 K-means 主色聚类**（转 CIELAB 后聚类）
  得到调色板；打印时长/重量取详情里的 `printDuration` / `weight`。
- **MakerWorld**：页面接口（`search-service` 搜索 + `design-service` 详情）。
  详情里的每个打印配置（instance）都带**精确的 filament 颜色、材料、预计打印时长**。

## 核心优点

- 不是「按颜色搜索」，是「按我现有耗材反查能打的」；
- 颜色匹配用 CIEDE2000 + 最优二分匹配，不是随便比 RGB；
- 每条结果直接给「几色 / 多久 / 要不要支撑」的人话复杂度；
- 本地缓存，第二次搜索毫秒级；不下载、不打印、不改你的模型。

## 当前限制（v1 非目标）

- 不做账号体系、不做切片、不做自动下载/打印；
- 只接 Printables + MakerWorld（Thangs / Cults3D / Thingiverse 留到 v2）；
- 不做「设计意图色 vs 作者随手选色」的语义判断，先用阈值 + 人工反馈调参；
- Printables 的颜色来自封面聚类，白底/灰底模型可能被低估或偏高，属于已知误差。

## 目录结构

```
app/
  main.py            FastAPI 入口与 API
  service.py         抓取编排 + 匹配 + 排序
  color.py           sRGB↔CIELAB、CIEDE2000、K-means 调色板
  matching.py        Hungarian 最优二分匹配
  imaging.py         图片下载 + 主色提取
  db.py              SQLite 缓存
  sources/
    printables.py    Printables GraphQL
    makerworld.py    MakerWorld（经 camofox-browser）
static/              单页前端（原生 HTML/CSS/JS）
tests/               颜色科学 / 匹配 单元测试
docs/                运行与验收说明
```

## 测试

```bash
python3 -m unittest discover -s tests -v
```

## 常见故障

| 现象 | 处理 |
| --- | --- |
| 搜索 0 结果，提示模型库为空 | 先点「抓取/刷新模型库」 |
| MakerWorld 抓取失败 | 启动 `camofox-browser`（`http://localhost:9377`），首次需等 Cloudflare 过盾约 20–60 秒 |
| Printables 报 403 / throttled | 程序内置退避重试；等待 1–2 分钟再试 |
| 想清空缓存重抓 | 删除 `data/cache.db` 后重启 |
