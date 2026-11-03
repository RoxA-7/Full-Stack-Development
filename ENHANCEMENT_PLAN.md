# Vinyl Record Discussion API — 优化增强计划

> 历史可选增强方案，并非本轮必做清单，也不是当前已实现功能声明。本轮实际执行结果见 `CW1_COMPLETION_PLAN.md`，当前提交产物见 `submission/`，旧版冻结于 `_frozen/`。

> 对象：`Full Stack S&D`（最新版，学生 Weiqi Luo / B01089309）
> 依据：2026-10-23 更新的要求（`API Coursework Clinic - Detail.pdf`、`Slides`、`Top 5 Tips`、`CW1 Assessment Grid.xlsx`）+ `COM661 CW1 Specification.pdf` 的 rubric
> 基线数据：2026-10-27 实测（pytest 236/236、Newman 77 请求 / 127 断言 / 0 失败、62 项冒烟全过、库 10,000 releases / 49,594 tracks / 99,164 comments）
>
> ⚠️ 本文件放在项目根目录，**不会**被 `submission/build_archives.py` 打进提交包——它的 `CODE_PATTERNS` 在根目录只收 `app.py`、`pytest.ini`、`README.md`、`.gitignore`。请不要手动把它加进 zip。

---

## 0. 先纠正两个常见误解（重要，避免做无用功）

### 0.1 地理查询**不是必须项**

要求原文（Clinic 2.2，p.5）是**条件式**的，不是清单式：

> "Geolocation data is a particularly good source of complex functionality and **where your dataset contains this**, you should definitely consider exploiting it."
>
> "**If your dataset does not contain coordinate information** but does have a location field (such as a town), then you should **consider** adding randomly generated (but realistic) coordinate data"

再看 rubric 70–79% 那一档：

> "evidence of complex queries **such as** multi-valued search, aggregation pipeline, geo-location queries, **etc.**"

`geo-location` 只是 `such as ... etc.` 里的**一个举例**，不是必答项。所以：

| 情形 | 是否必须做 geo 查询 |
|---|---|
| 数据集本身带坐标（如 LMZ 的 OSM 徒步路线） | 应当用——不用等于放过现成的加分点 |
| 数据集无坐标、但有地点类字段（country / city） | "可以考虑"补合成坐标，**可选** |
| 数据集与地理位置无关 | 不做完全不影响评分；LWH 和 RYL 都没做 |

**对本项目（Vinyl）的建议：不做。** 理由：

1. 你的 `country` 字段是**发行市场/国家**（Discogs 的 `country` 语义是"发行国"，且取值里混着 `Europe`、`UK & Europe`、`Benelux` 这种市场区域），它不是一个"点"。给市场区域硬编坐标再做 `$near`，是"假数据套假查询"，反而会削弱你现有数据论证的可信度（Clinic 1.3 要求合成数据必须 realistic）。
2. 你自评里已经诚实写了"no geo query"并因此把 Database Functionality 停在 72–78——这是**正确**的自我判断，不需要为了一个举例去改数据模型。
3. 想补查询复杂度，有性价比更高的路径：**文本索引检索 + 范围/多字段 + `$lookup`/`$bucketAuto`/`$setWindowFields`/`$merge`**（见增强 3），这些同样属于 rubric 明确认可的"复杂查询"，而且不需要动数据集。

> 如果将来真的想加地理维度，唯一"说得通"的做法是新增一个**真实来源**的 `record_shops`（唱片店）集合，带真实城市坐标，然后 `$geoNear` 找"附近有哪些店在卖这张碟"。但这等于扩充数据集，需要重新做数据论证、重新生成提交包，约 +6h，性价比低，**不建议在本轮做**。

### 0.2 路由数量**不是评分项**

rubric 里没有任何"端点数量"指标。真正的判据是这两句：

| 出处 | 原文 | 含义 |
|---|---|---|
| Specification · Marking Criteria | "Provision of API endpoints as RESTful resources with appropriate use of HTTP verbs and status codes" | 看**质量**（RESTful 设计、动词、状态码），不看数量 |
| Rubric · Usability 70–79% | "a **comprehensive range of functionality** that could potentially support **multiple front-end applications**" | 看**功能覆盖面** |
| Rubric · API Structure 80–100% | "a level of functionality **far in advance of** the demonstration application" | 看**是否明显超出 Biz Directory** |

所以 23 条本身不会因为"少"而扣分。**真正的风险是**：Biz Directory 示例本身就有 20 多条端点，你的 23 条在数量级上和示例持平——审核者很难从路由表上看出"显著超出示例"。这不是数字问题，是**功能覆盖**问题：前端真正会用到、而你现在没有的几类能力缺位：

- 没有独立**搜索**端点（现在靠 `/releases?q=` 捎带）
- 没有**用户资料/我的评论**（有 `/auth/me` 但无 PATCH 改资料、无"我的评论"）
- 没有**管理员用户管理**（改角色、看用户列表）——而且你现在注册强制 `role=user`，marker 拿不到 admin 权限（你自评里也承认了这个 gap）
- 没有**相似/推荐**
- 没有**元信息**端点（OpenAPI、路由清单）

**结论：不要为了数字堆端点，但要把上面这些补上——目标 40 条左右，每条都能说清"前端哪个页面用它"。**

---

## 1. 现状基线（2026-10-27 实测）

| 维度 | 现状 | 说明 |
|---|---|---|
| 路由 | **23** | GET 11 / POST 6 / PATCH 3 / DELETE 3；**PUT = 0**（405） |
| pytest | **236 passed** | 0 failed / 0 skipped / 0 error |
| Newman | **77 请求 / 127 断言 / 0 失败** | 断言/请求 = **1.65**（偏低） |
| 索引 | releases **4** 个（`_id`、`discogs_release_id` unique、`genres`、`year`）+ users.username unique + `_auth_revocations.expires_at` TTL | 无文本索引、无复合索引 |
| 聚合 | `$facet` / `$match` / `$project` / `$group` / `$setUnion` / `$filter` / `$map` / `$reduce` / `$unwind` / `$sort` / `$replaceRoot` | 缺 `$lookup` / `$bucketAuto` / `$setWindowFields` / `$merge` / `$densify` |
| OpenAPI | **无** | 无 `/openapi.json`，无 schema 定义 |
| ETag / 304 | **无** | |
| 限流 | **无** | 无限流、无速率头 |
| 幂等 | **无** | 重复 POST 会重复创建 |
| 审计 | 仅文档内 `created_by` / `updated_by`；**删除不记录** | 无审计集合、无 admin 审计端点 |
| 登出撤销 | **有**（`_auth_revocations` + TTL） | 五家里唯一，保持 |
| 子文档 `_id` | tracks / comments 两级都有 | 满足 Clinic 1.5 / Tips 3 |
| 合成数据标注 | 99,164/99,164 全部 `is_demo=true` | 保持 |

---

## 2. 改动 → 评分映射

| 增强项 | 主要受益的评分项（权重） | 预期效果 |
|---|---|---|
| 1. API 规模 / 功能覆盖 | API Structure 25% + Usability 25% | 23→~40，补齐前端所需能力，坐实"comprehensive range" |
| 2. 索引丰富度 | Database Functionality 25% | 从 4 个索引到 10+，可写进设计文档并被 `explain()` 证明 |
| 3. 进阶聚合 | Database Functionality 25%（80+ 档：课程材料之外的查询） | 补 `$lookup`/`$bucketAuto`/`$setWindowFields`/`$merge`/`$densify` |
| 4. OpenAPI 3 | API Structure 25%（80+ 档：课程材料之外的 Python/工程实践） | 自动生成的机器可读契约 + `/openapi.json` |
| 5. ETag / 304 | API Structure 25% + Usability 25% | 条件请求、省带宽的"立刻可用"能力 |
| 6. 限流 + Retry-After | Usability 25%（错误处理）+ API Structure | 429 语义完整，防滥用 |
| 7. 幂等键 | API Structure 25% + Usability 25% | 写操作的重复提交安全，属于"超出示例"的工程细节 |
| 8. 审计集合 | Usability 25%（Clinic 3.2 明确要求） | 记录"谁改了什么"，含删除；可做"最活跃用户" |
| 9. Postman 断言密度 | Submission Package 10% + 测试证据 | 1.65 → 4.0+，失败路径覆盖可被量化 |
| 10. 交付包卫生 | Submission Package 10% | 代码 zip 去掉 5 个 PDF、README 数字修正 |

---

## 3. 八项增强的详细设计

### 增强 1 — API 规模与功能覆盖（23 → 约 40）

**原则**：每条新端点都要有"前端哪个页面/交互用它"的一句话理由；不做纯凑数端点。

#### 1.1 读侧（`vinyl_api/catalogue.py` 或新拆 `search.py` / `users_bp`）

| 新端点 | 用途 | 实现要点 |
|---|---|---|
| `GET /api/v1/search?q=&type=all\|release\|track\|comment` | 全站搜索页 | 多集合并行检索 + 统一命中结构（`{type, id, title, snippet, score}`）；`q` 走文本索引（见增强 2） |
| `GET /api/v1/genres` | 筛选器下拉 | `distinct` 语义 + 计数（复用 `statistics.py:36-45` 的 `$setUnion` 逻辑，抽成公共函数） |
| `GET /api/v1/countries` | 筛选器下拉 | 同上；顺带修掉 `country` 取值里混入的市场区域（在文档里说明白） |
| `GET /api/v1/releases/{id}/similar?limit=` | "你可能也喜欢" | 共享 genre/style 数排序：`$setIntersection` + `$size` 打分 |
| `GET /api/v1/users/{id}` | 公开用户页 | 只返回 `username`、注册时间、评论数；**绝不含 email/hash** |
| `GET /api/v1/users/{id}/comments` | 用户评论列表 | 跨 release 反查评论：`$unwind` 两级 + `$match` `comments.user_id` |
| `GET /api/v1/users/me/comments` | "我的评论" | 同上 + 当前 token |

#### 1.2 用户与管理员（新拆 `vinyl_api/users.py`，注册为第 5 个 Blueprint）

| 新端点 | 用途 | 权限 |
|---|---|---|
| `PATCH /api/v1/users/me` | 改显示名/偏好 | 登录 |
| `DELETE /api/v1/users/me` | 注销账号 | 登录（评论置为 `[deleted]` 或级联删） |
| `GET /api/v1/admin/users?page=` | 用户管理列表 | admin |
| `PATCH /api/v1/admin/users/{id}/role` | 授/撤 admin | admin |
| `GET /api/v1/admin/audit?page=` | 审计日志 | admin（见增强 8） |
| `GET /api/v1/admin/stats/refresh`（POST） | 物化统计 | admin（见增强 3 的 `$merge`） |

> ⚠️ 顺带修掉一个**真实的可用性问题**：现在注册强制 `role=user`，marker 没有 admin 密码就永远测不了 admin 端点（你自评里也写了）。解决办法二选一：
> - **推荐**：文档里明确给出种子 admin 的用法，并在 `.env.example`/README 写清 `admin_password` 从哪来（不能把真实密码写进提交包）；
> - 或加一个"首个注册用户自动成为 admin"的引导逻辑（要写清安全前提）。

#### 1.3 写侧（`vinyl_api/writes.py`）

| 新端点 | 用途 | 要点 |
|---|---|---|
| `PUT /api/v1/releases/{id}` | **补齐 rubric 明列的 PUT**（全量替换） | 与 PATCH 共享 schema，但要求必填全部可写字段；语义差异写进 `dev/CRUD.md` |
| `PUT /api/v1/releases/{id}/tracks/{tid}` | 同上，子文档层 | |
| `POST /api/v1/releases/{id}/tracks/{tid}/comments/{cid}/like` | 点赞 | `$addToSet` 存 `liked_by[]`，返回 `like_count`；重复点赞幂等（不 409） |
| `POST /api/v1/releases/bulk` | 批量创建（可选） | 全批校验后一次写入，部分失败返回 207/422 明细 |

#### 1.4 元信息

| 新端点 | 用途 |
|---|---|
| `GET /api/v1/openapi.json` | 机器可读契约（增强 4） |
| `GET /api/v1/endpoints` | 路由清单，供文档生成/测试比对自动核对 |

**目标**：23 → **约 40 条**（+17）。每条都要进 `docs`/端点汇总 PDF/Postman。

---

### 增强 2 — 索引丰富度（4 → 10+）

改 `vinyl_api/` 里新增 `indexes.py`（或在 `create_app()` 里显式建），并在测试里断言索引集合。

| 索引 | 目的 | 备注 |
|---|---|---|
| `{title: "text", "artists.name": "text", "labels.name": "text"}` 权重 title=10/artist=5/label=2 | 取代 `literal_regex` 做搜索（`/search`、`/releases?q=` 长查询走 `$text`） | 需要 `$text` + `$meta: "textScore"` 排序 |
| `{genres: 1, year: -1}` | 复合：按 genre 筛 + 年份排序 | 覆盖最常见列表查询 |
| `{country: 1, year: -1}` | 同上，按国家 | |
| `{"artists.name": 1}` | multikey：按艺术家筛 | |
| `{styles: 1}` | multikey：按风格筛 | |
| `{year: 1, _id: 1}` | 稳定分页排序 | 现有 `year` 单键可升级 |
| `{discogs_release_id: 1}` unique partial（已有） | 幂等导入 | 保持 |
| `{username: 1}` unique（已有） | 登录/注册 | 保持 |
| `{expires_at: 1}` TTL（已有，仅撤销表） | 自动清理 token | **保持：不要给业务集合加 TTL** |

**必须交付的证据**：
- 一个 pytest 断言 `index_information()` 含全部期望索引；
- 每个新索引至少一句话说明它服务哪个查询，写进设计文档；
- 可选加分：对 `/releases?genre=&year_min=` 做一次 `explain("executionStats")`，把 `IXSCAN` 截图放进设计文档（证明索引真被用上）。

---

### 增强 3 — 进阶聚合（补 rubric 80+ 档的"课程材料之外"）

现有 `$facet` 已很好，但缺 5 个能明显抬档的阶段。建议新增：

| 新技术 | 落在哪个端点 | 说明 |
|---|---|---|
| **`$lookup`**（+ `pipeline` 子管道） | `GET /api/v1/stats/contributors` | 评论按 `user_id` 聚合 → `$lookup` 到 `users` 补 `username`/注册时间 → 贡献榜。**这是文档型数据库里唯一自然的"join"演示** |
| **`$bucketAuto`** | `GET /api/v1/stats/years` | 年份/年代自动分桶（1956–2010），让数据自己决定桶边界 |
| **`$setWindowFields`** | `GET /api/v1/stats/top-artists` | 用 `$rank` / `$denseRank` 在"每个 decade 内"给艺术家排名 |
| **`$merge`** | `POST /api/v1/admin/stats/refresh` | 把统计结果物化到新集合 `stats_cache`，读端点优先读缓存（`source: "cache"` 标记） |
| **`$densify` + `$fill`** | `GET /api/v1/stats/years?continuous=true` | 把没有发行年份的空档补齐，前端画折线图不断线 |
| **`$expr`** | `?min_comments_per_track=` | 比较同文档两个字段（评论数 / 曲目数） |
| （已有）`$facet` | 所有列表/统计 | 保持 |

**验收**：每个新阶段都要有 (a) 代码位置、(b) pytest 形状断言、(c) Postman 请求、(d) 设计文档里一句"为什么用这个阶段而不是应用层计算"。

---

### 增强 4 — OpenAPI 3

**新增**：`dev/build_openapi.py` → 生成 `docs/openapi.json`（**把 `docs/` 加进代码包**，见增强 10）→ 由 `GET /api/v1/openapi.json` 提供。

要求：

1. `info`（title/version/description/license）+ `servers`（`http://127.0.0.1:5001/api/v1`）。
2. `components.securitySchemes.bearerAuth`（`http`/`bearer`/`JWT`），需要鉴权的操作挂 `security`。
3. `components.schemas`：`Release`、`Track`、`Comment`、`User`、`Pagination`、`Error`（每个字段带 type/format/enum/示例）。
4. 每个 operation：`operationId`、`summary`、`tags`、**全部参数**（含 query 的类型/范围/默认值）、所有响应（200/201/204/400/401/403/404/405/409/413/415/429/503）。
5. **自动校验脚本**：对比 `app.url_map` 与 `openapi.json` 的 paths，要求 100% 双向覆盖（0 缺 0 多），并把结果写进 README/自评。
6. 生成器**不要手写路由表**——从蓝图注册表/装饰器元数据推导，否则以后加端点就会漂移（这也是旧版 LWH 犯过的错：`API_ENDPOINTS.md` 有 37 处权限写错）。

---

### 增强 5 — ETag / 304 条件请求

**实现位置**：`common.py` 加一个 `conditional_response(payload, *, version_key=None)` 帮助函数，在 `catalogue.py` 的 GET 路由里调用。

| 端点类型 | ETag 来源 | 说明 |
|---|---|---|
| 单个资源 `GET /releases/{id}`、`/tracks/{tid}`、`/comments/{cid}`、`/users/{id}` | `f'W/"{_api_revision}-{updated_at_ns}"'` | 文档自带 `_api_revision`，天然适合做强/弱校验；`updated_at` 兜底 |
| 列表/统计端点 | `W/"<sha256(query + total + max(updated_at))>"` | 查询参数参与哈希，缓存不能串号 |
| 静态图/无图片（本项目无图） | — | 不适用 |

行为：

- `GET` 响应统一带 `ETag` + `Cache-Control: private, max-age=0, must-revalidate`；
- 请求带 `If-None-Match` 且匹配 → **304**，空 body，仅回 `ETag`/`Cache-Control`；
- 写入成功后 `_api_revision` 自增（已实现于 `mutations.py:54`），因此下一轮 GET 的 ETag 自然变化 → 可以直接在 Postman 里演示"改一次 → ETag 变 → 304 失效"。

**测试**：200→带 ETag；同 ETag 再请求→304；PATCH 后旧 ETag→200 新内容。至少 3 条 pytest + 2 条 Postman。

---

### 增强 6 — 限流 + Retry-After

**实现位置**：`vinyl_api/ratelimit.py`（新模块）+ `__init__.py` 注册 `before_request`。

| 项 | 规则 |
|---|---|
| 维度 | 已登录按 `sub`（token 用户），未登录按 `request.remote_addr` |
| 算法 | 令牌桶（或 60s 滑动窗口），默认 `RATE_LIMIT_PER_MINUTE=120`，从环境变量读，**测试环境置高或关闭** |
| 超限 | **429** `{"error": {"code": "RATE_LIMITED", "message": "Too many requests; retry after N seconds."}}` |
| 响应头 | `Retry-After: N`、`X-RateLimit-Limit`、`X-RateLimit-Remaining`、`X-RateLimit-Reset`（**每一个响应都带**，不只 429） |
| 白名单 | `/api/v1/health` 不计入（或给更高额度），便于监控/探活 |
| 存储 | 单进程内存字典足够；在文档里注明"多进程部署需换 Redis"，这本身就是加分的设计意识 |

**测试**：把上限调到 2，第 3 次请求 429 + `Retry-After` 存在 + 窗口过后恢复 200。

---

### 增强 7 — 幂等键（Idempotency-Key）

**实现位置**：`vinyl_api/idempotency.py`（新模块）+ `writes.py` 的 POST 路由加 `@idempotent`。

| 项 | 规则 |
|---|---|
| 触发 | 请求头 `Idempotency-Key`（可选；不传则行为不变，保持后向兼容） |
| 存储 | 新集合 `idempotency_keys`：`{_id: hash(key+user+route+body_sha256), key, user_id, route, request_sha256, status, body, created_at, expires_at}` |
| 首次 | 正常执行，把响应状态/体存下来 |
| 重放（同 key + 同 body） | 直接返回存储的响应，加头 `Idempotent-Replay: true`，**不重复写库** |
| 冲突（同 key + 不同 body） | **409** `{"code": "IDEMPOTENCY_CONFLICT"}` |
| 过期 | 24h（TTL 索引建在 `expires_at` 上——这里是**该用 TTL 的正确场景**） |
| 并发 | `insert_one` 唯一索引冲突 → 说明有同 key 在跑，返回 409 或等待 |

**测试**：连发两次同 key → 第二次 `Idempotent-Replay: true` 且库里只多 1 条；同 key 改 body → 409。

---

### 增强 8 — 审计集合（Clinic 3.2 明确要求）

**实现位置**：新集合 `_audit` + `writes.py` 统一装饰器 `@audited(action=...)`。

```json
{
  "at": "2026-10-27T02:30:00Z",
  "actor_id": "ObjectId",
  "actor_username": "weigi",
  "method": "PATCH",
  "route": "/api/v1/releases/{id}/tracks/{tid}",
  "action": "track.update",
  "target": {"release_id": "...", "track_id": "..."},
  "revision_before": 3,
  "revision_after": 4,
  "ip": "127.0.0.1",
  "user_agent": "PostmanRuntime/7.x"
}
```

要点：

- **必须覆盖 DELETE**——现在 `writes.py:49-59` 的删除完全不记录 actor，这是当前最大的合规缺口；
- 写入失败不要留审计（或标 `outcome: "failed"`）；
- `GET /api/v1/admin/audit?page=&actor=&action=` 供 admin 查；
- 顺带兑现 Clinic 3.2 建议的加分端点：`GET /api/v1/stats/contributors`（最活跃用户/最多编辑）。
- 索引：`{at: -1}`、`{actor_id: 1, at: -1}`、`{action: 1}`。

---

### 增强 9 — Postman 断言密度（1.65 → 4.0+）

现在 127 断言 / 77 请求。目标：**~100 请求 / 380–450 断言**。

给每个请求套用"标准断言包"（可在集合的 `pm.test` 里复用片段）：

```javascript
// 1) 状态码
pm.test("status code is " + expected, () => pm.response.to.have.status(expected));
// 2) 内容类型
pm.test("content-type is JSON", () => pm.response.to.have.header("Content-Type", /application\/json/));
// 3) 信封形状
pm.test("response has data envelope", () => pm.expect(pm.response.json()).to.have.property("data"));
// 4) 列表页要检查分页字段
pm.test("pagination fields present", () => {
  const p = pm.response.json().pagination;
  pm.expect(p).to.include.keys("page", "per_page", "total", "total_pages", "has_next", "has_previous");
});
// 5) 首元素字段类型
pm.test("first row has expected shape", () => {
  const row = pm.response.json().data[0];
  pm.expect(row).to.have.property("id");
  pm.expect(row.year).to.be.oneOf([null, "number", "integer", "string"]); // 视实际
});
// 6) 错误路径：错误码 + 字段名
pm.test("error names the offending field", () => {
  const e = pm.response.json().error;
  pm.expect(e.code).to.eql("INVALID_QUERY");
  pm.expect(e.message).to.include("per_page");
});
// 7) 协议头（按端点选用）
pm.test("ETag present", () => pm.response.to.have.header("ETag"));
pm.test("429 carries Retry-After", () => pm.response.to.have.header("Retry-After"));
pm.test("401 carries WWW-Authenticate", () => pm.response.to.have.header("WWW-Authenticate"));
```

另外两个结构性改进：

1. **失败路径专设文件夹**（现在散在各 stage）：`00 Negative` 下一个端点至少 2 条反向用例（401/403/400/404/409）。
2. **集合级邀请检查**：每个文件夹开头一条 `pm.test("folder has N requests")` 之类的自检，防止漏跑。

> 顺带：**API 文档不要用这个测试集发布**。现在 `CW1_API_Documentation.pdf` 里会出现 `PASTE_AFTER_CREATE`、`PASTE_AFTER_LOGIN` 这类占位符。建议**另建一个"文档用集合"**（真实样例 ID、无测试脚本、无占位符）再 `Publish docs`，观感专业得多。

---

### 增强 10 — 交付包卫生（不属功能，但直接影响 Submission Package 10%）

| 问题 | 现状 | 改法 |
|---|---|---|
| 代码 zip 塞了 5 个 PDF | `build_archives.py:35` 的 `CODE_PATTERNS` 含 `"submission/*.pdf"`，导致 zip 3.0MB 里 99.8% 是 PDF | 删掉这一行；代码包只放源码/测试/工具/集合 |
| README 体积数字全错 | 写 125.8KB / 914.7KB / 1.22MB，实际 3.0MB / 6.4MB / 8.1MB | 改为构建脚本自动写入实际值，或删掉硬编码 |
| README 内容过期 | 第 49 行"下表是 1,500 条规模"；§四"仍需填写姓名与学号"（实际已填） | 按现状重写，或改成"由脚本生成" |
| 自评数字自相矛盾 | p3「137 缺年份/10 缺国家」正确，p5「Twenty…one」错误；1,095 艺术家（实际 5,175）；19,057 缺时长（实际 19,059）；44 国家（实际 43+null） | 全部从库/验证报告重新取值；建议加一个 `dev/check_selfeval_numbers.py` 自动比对 |
| 自评未按十分制 | 现在给百分比区间 | 按 `CW1 Assessment Grid.xlsx` 五行填 **/10 + 一句理由**，导出 PDF（这是五家共性缺口） |
| 测试报告无截图 | 18 页纯表格 | 补 1–2 页 Postman Collection Runner 截图（测试名 + pass/fail） |
| 缺设计文档 | 取舍散在 README/dev/*.md | 出一份 2–3 页 `DESIGN_AND_DEVELOPMENT`：数据模型（三层嵌入 vs 引用）、pipeline 算法、索引选择、并发/幂等/限流取舍、替代方案 |
| 缺视频 | 无 | 学生本人录 ≤5 分钟（脚本已有） |

---

## 4. 执行顺序与工作量（建议 3 个迭代）

> 剩余时间：今天 2026-10-27，截止 **2026-11-06 12:00**，约 10 天。

### 迭代 A（必做，约 6–8h）——先堵"会被明显扣分"的口子
1. 自评表改十分制 + 修 4 处矛盾数字（1h）
2. 交付包卫生：`build_archives.py` 去掉 `submission/*.pdf`、README 数字（1h）
3. 审计集合含 DELETE（2h）
4. Postman 补失败路径 + 断言包（2h）
5. 出设计文档 2–3 页（1–2h）
6. **录视频**（学生本人；脚本已备）

### 迭代 B（冲档位，约 8–10h）
7. 索引丰富度（1.5h）
8. 进阶聚合：`$lookup`（contributors）、`$bucketAuto`（years）、`$setWindowFields`（top-artists）、`$merge`（stats_cache）、`$densify`（years 连续化）（4h）
9. ETag / 304（1.5h）
10. 限流 + Retry-After（1.5h）
11. 幂等键（2h）

### 迭代 C（功能宽度，约 6–8h）
12. 新路由套件（搜索/用户/管理员/相似/元信息，+17 条）（4h）
13. `PUT` 全量替换（1h）
14. OpenAPI 3 生成器 + `/openapi.json`（2h）
15. Postman 集合重建（含新端点）+ 断言密度提到 4.0+（2h）

**每完成一项，立刻**：`pytest` 全绿 → 跑 Newman → 重生成受影响 PDF → 更新 README/自评数字。

---

## 5. 交付物重生成依赖顺序

```
改代码
  └─ pytest（必须 236+ 全绿，新增用例后更多）
      └─ 起服务 + Newman（必须 0 失败）
          ├─ 端点汇总 PDF      ← 依赖 url_map（脚本自动枚举）
          ├─ 代码清单 PDF      ← 依赖源码
          ├─ Postman 测试报告  ← 依赖 newman/runner 导出 JSON
          ├─ API 文档 PDF      ← Postman Publish docs（用"文档用集合"）
          ├─ 自评表 PDF        ← 依赖最终覆盖率与分数
          ├─ 代码 zip          ← 去掉 submission/*.pdf
          └─ mongoexport zip   ← 依赖库（数据变了要重导）
```

**注意**：新增集合（`_audit`、`idempotency_keys`、`stats_cache`）后，`mongoexport` 要**逐集合重导**，README 里的集合数也要从 3 改成 6。

---

## 6. 回归与验收清单

每项都要能"按命令复现"，不接受"我觉得没问题"：

- [ ] `python -m pytest -q` → 0 failed / 0 error（当前 236，目标 300+）
- [ ] `node .dev\npm\node_modules\newman\bin\newman.js run "postman\COM661_Vinyl_API_Test_Suite.postman_collection.json" -e <env> --env-var base_url=http://127.0.0.1:5205` → 0 failed
- [ ] 断言/请求 ≥ 4.0
- [ ] `app.url_map` 路径数 → **≥ 40**，且每条都有文档
- [ ] `openapi.json` 与 `url_map` 双向 100% 覆盖（脚本断言）
- [ ] `db.releases.index_information()` 含全部期望索引（pytest 断言）
- [ ] `GET /releases/{id}` → 带 `ETag`；`If-None-Match` → 304
- [ ] 限流阈值调 2 → 第 3 次 429 + `Retry-After`
- [ ] 同 `Idempotency-Key` 连发两次 → 只建 1 条 + `Idempotent-Replay: true`
- [ ] 删除一条 release 后，`_audit` 里有 actor 记录
- [ ] 交付 PDF 内 **0** 个 `<Full Name>` / `<Student ID>` / `TODO` / `PASTE_*`
- [ ] 代码 zip 内 **无** `.env` / `.secrets` / `demo_credentials` / `*.pdf` / `installers/*.exe`
- [ ] 提交包 README 里的每个数字与实际产物一致（脚本核对）
- [ ] 视频存在且 ≤5 分钟

---

## 7. 明确不要做的事（避免踩回旧版的坑）

1. **不要给业务集合适用 TTL**。旧版四家的数据都是被 TTL 删掉的（LMZ 436→289、LWH 201→1、RYL 374→355）。TTL 只用于 `_auth_revocations`、`idempotency_keys` 这类"本来就该过期"的记录。
2. **不要为了凑路由数而堆无意义端点**。每条都要能回答"前端哪个页面用"。
3. **不要为了 geo 而造假坐标**（见 §0.1）。
4. **不要手写路由清单/权限表**。旧版 LWH 的 `API_ENDPOINTS.md` 有 37 处权限与代码不符——一律从代码生成。
5. **不要在文档里写未被代码兑现的能力**。旧版几家都出现过"PLAN 承诺 `$unionWith`/幂等键，代码里没有"的情况，自评会因此被判夸大。
6. **不要把 `dev/installers/Postman-win64-Setup.exe`（213MB）或 `.secrets/` 打进任何包**（现在已排除，保持）。
7. **不要改动已通过的 236 个测试的语义**；新增功能用新文件 + 新用例，避免回归。

---

## 附录 A — 目标路由清单（23 → 40）

| # | 方法 | 路径 | 权限 | 状态 |
|---|---|---|---|---|
| 1 | GET | `/api/v1/health` | public | 已有 |
| 2 | GET | `/api/v1/releases` | public | 已有 |
| 3 | GET | `/api/v1/releases/{id}` | public | 已有 |
| 4 | GET | `/api/v1/releases/{id}/tracks` | public | 已有 |
| 5 | GET | `/api/v1/releases/{id}/tracks/{tid}` | public | 已有 |
| 6 | GET | `/api/v1/releases/{id}/tracks/{tid}/comments` | public | 已有 |
| 7 | GET | `/api/v1/releases/{id}/tracks/{tid}/comments/{cid}` | public | 已有 |
| 8 | POST | `/api/v1/auth/register` | public | 已有 |
| 9 | POST | `/api/v1/auth/login` | public | 已有 |
| 10 | GET | `/api/v1/auth/me` | login | 已有 |
| 11 | GET | `/api/v1/auth/admin-status` | login | 已有 |
| 12 | POST | `/api/v1/auth/logout` | login | 已有（唯一有撤销） |
| 13 | POST | `/api/v1/releases` | admin | 已有 |
| 14 | PATCH | `/api/v1/releases/{id}` | admin | 已有 |
| 15 | DELETE | `/api/v1/releases/{id}` | admin | 已有 |
| 16 | POST | `/api/v1/releases/{id}/tracks` | admin | 已有 |
| 17 | PATCH | `/api/v1/releases/{id}/tracks/{tid}` | admin | 已有 |
| 18 | DELETE | `/api/v1/releases/{id}/tracks/{tid}` | admin | 已有 |
| 19 | POST | `/api/v1/releases/{id}/tracks/{tid}/comments` | login | 已有 |
| 20 | PATCH | `.../comments/{cid}` | owner/admin | 已有 |
| 21 | DELETE | `.../comments/{cid}` | owner/admin | 已有 |
| 22 | GET | `/api/v1/stats/genres` | public | 已有 |
| 23 | GET | `/api/v1/stats/comment-activity` | public | 已有 |
| 24 | GET | `/api/v1/search` | public | 新增 |
| 25 | GET | `/api/v1/genres` | public | 新增 |
| 26 | GET | `/api/v1/countries` | public | 新增 |
| 27 | GET | `/api/v1/releases/{id}/similar` | public | 新增 |
| 28 | GET | `/api/v1/users/{id}` | public | 新增 |
| 29 | GET | `/api/v1/users/{id}/comments` | public | 新增 |
| 30 | GET | `/api/v1/users/me/comments` | login | 新增 |
| 31 | PATCH | `/api/v1/users/me` | login | 新增 |
| 32 | DELETE | `/api/v1/users/me` | login | 新增 |
| 33 | GET | `/api/v1/admin/users` | admin | 新增 |
| 34 | PATCH | `/api/v1/admin/users/{id}/role` | admin | 新增 |
| 35 | GET | `/api/v1/admin/audit` | admin | 新增 |
| 36 | POST | `/api/v1/admin/stats/refresh` | admin | 新增 |
| 37 | PUT | `/api/v1/releases/{id}` | admin | 新增（补 rubric 的 PUT） |
| 38 | POST | `.../comments/{cid}/like` | login | 新增 |
| 39 | GET | `/api/v1/stats/{years,top-artists,contributors}` | public | 新增（3 条，合计 41） |
| 40 | GET | `/api/v1/openapi.json`、`/api/v1/endpoints` | public | 新增（合计 42） |

> 实际落地时以"能说清用途"为准，40±3 都可接受。

---

## 附录 B — 一句话给审核者的卖点（写进自评/视频）

> "23 条路由的三层嵌套 API，在 10,000 张唱片 / 49,594 曲目 / 99,164 条标注评论上实现了：完整三层 CRUD、逐 token 的 JWT 撤销、CAS 并发控制、级联删除、7 类聚合（含 `$lookup` / `$bucketAuto` / `$setWindowFields` / `$merge` / `$densify`）、ETag 条件请求、令牌桶限流、写操作幂等与审计留痕，并由 300+ pytest 与 400+ Postman 断言（含全失败路径）验证。"

---

*本计划生成于 2026-10-27，基于实测基线。每完成一项请勾掉验收清单里对应条目。*
