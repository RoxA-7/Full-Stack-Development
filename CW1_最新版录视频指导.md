# CW1 最新版录视频指导（5 分钟以内）

**Weiqi Luo / B01089309 · COM661 Vinyl Record Discussion API**

> 本指南对应 `submission/candidate/` 最新版：**25 个操作、五个 Blueprint、完整元数据 PUT、可解释的相似唱片推荐**。
>
> 正式要求包含三部分：①应用领域与数据集；②使用 Postman 演示 API；③代码走查，重点解释复杂实现。**视频最长 5 分钟，建议控制在 4:45–4:55。**不要依靠超时容差。
>
> 这是新录/补录指南，不表示此前的视频未完成。若只补录新增功能，应替换原视频相应片段，避免拼接后超过总时长。`submission/VIDEO_SCRIPT.md` 是旧版脚本，里面的集合名称、请求数量及部分数据数字不再适用于本轮。

---

## 一、先决定录什么

**推荐路线：数据与模型 → 公开读取 → 相似推荐 → 权限与 PUT → 测试结果 → 三个关键代码文件。**

五分钟不需要逐一点击 25 个操作，也不需要现场运行全部 pytest。重点是“能运行、能解释、知道局限”，不是尽可能多地报功能名称。

必须讲清的四件事：

1. 这是 **release edition（发行版本）**，不是去重后的“唯一专辑”；模型为 release → tracks → comments。
2. 评论是明确标记的演示数据，不是 Discogs 真实评论。
3. 相似推荐根据标签交集计算，能解释分数，不是个性化推荐或流行度预测。
4. PUT 替换全部可写元数据，**不是把曲目、评论一起覆盖掉**；重复相同请求不继续修改时间戳。

---

## 二、录前准备：这些操作不要占用视频时间

### 1. 界面和声音

- 关闭微信、邮件、浏览器等通知；关闭无关窗口。
- Postman 保持正常缩放；编辑器代码字号以录屏后可读为准。
- 建议录 1080p，先录 15 秒确认麦克风、文字和状态码清晰。
- 提前打开以下代码文件，并通过搜索函数名定位，不要依赖旧脚本行号：
  - `vinyl_api/recommendations.py`：`similarity_pipeline`、`shared_labels`。
  - `vinyl_api/common.py`：`paginated`。
  - `vinyl_api/writes.py`：`replace_release_metadata`。
  - `vinyl_api/mutations.py`：`save`（最后简短说明并发保护）。
- 口播必须是你自己能解释的内容。下方英文是参考，不必逐字背诵；若课程另有语言要求，以老师要求为准。

### 2. 使用独立录制数据库，不碰原库

**不要对原始 `cw1_vinyl` 跑写入演示。此前自动验证的临时库和服务已经清理，不要以为旧的 5001 测试服务仍在运行。**

完整恢复说明见 `docs/REVIEW_SETUP.md`。以下是在项目根目录操作的简版，假设 MongoDB 正常运行、`mongoimport` 已在 PATH 中：

```powershell
# 必须选择一个尚未使用、且以 cw1_vinyl_ 开头的数据库名。
# 如果下面这个名字已用过，换一个名字，并同步替换后面的所有命令。
$videoDb = 'cw1_vinyl_video_01'

# 目标目录也应是新目录，不加 --drop，不覆盖已有数据库。
Expand-Archive -LiteralPath .\submission\candidate\CW1_MongoDB_JSON.zip -DestinationPath .\video_data_01

mongoimport --uri='mongodb://127.0.0.1:27017' --db=$videoDb --collection=releases --file=video_data_01/releases.json --jsonArray --stopOnError
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$videoDb --collection=users --file=video_data_01/users.json --jsonArray --stopOnError
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$videoDb --collection=_seed_metadata --file=video_data_01/_seed_metadata.json --jsonArray --stopOnError

# 私下输入你自己选的新密码；该命令不回显密码。
python dev/bootstrap_admin.py --database $videoDb --username video_admin

$env:MONGO_DATABASE = $videoDb
python app.py --port 5002
```

注意：

- 若 `python` 指错解释器，可使用本机 `D:\Python\python.exe`。
- 若提示找不到 `mongoimport`，使用你实际安装的 Database Tools 完整路径，或按 `docs/REVIEW_SETUP.md` 配置；不要临时更改已有数据库来省事。
- 当前 `_auth_revocations.json` 是空数组，**不需要导入**；退出登录时应用会按需创建集合。
- MongoDB 至少 **5.2**，因为推荐理由排序用了 `$sortArray`。
- 端口 5002 若已占用，换一个空闲端口并同步修改 Postman；不要结束不认识的进程。
- 保持 API 终端开启。先确认 `http://127.0.0.1:5002/api/v1/health` 返回 200。

### 3. 设置 Postman

导入：

```text
postman/COM661_Vinyl_API_Test_Suite.postman_collection.json
postman/environments/cw1_vinyl.local_environment.TEMPLATE.json
```

若导入提示替换已有环境，选择创建副本，保留原私密环境；可将新环境命名为 `CW1 - Video 5002`。选择这份录制环境，私下设置：

| 变量 | 值 |
|---|---|
| `base_url` | `http://127.0.0.1:5002` |
| `admin_username` | `video_admin` |
| `admin_password` | 刚刚自己设定的密码，保持 secret 类型 |

- 集合名称应为 **COM661 Vinyl API - Current Regression**。
- 不要用旧的 `Test Suite` 历史集合冒充最新版。
- **Final API Reference** 是 25 操作的文档参考集合，不是 94 请求的自动测试集合。
- 不要新增 `release_id`、`created_release_id` 等同名环境变量；它们由测试脚本在集合作用域维护。
- 不展示环境变量页、登录密码正文、完整 JWT、Authorization Header、Postman Console 或 `.secrets/`。

### 4. 先完整试跑，再准备现场 PUT

**A. 完整回归：**

1. Collection Runner 选择全部请求和四个顶层文件夹，保持原顺序，1 次 iteration。
2. 确认总请求数 **94**。文件夹的递归请求数为 **23 / 16 / 42 / 13**。
3. 实际运行，并核对自己的结果；当前已验证的基准为 **358 个断言通过、零失败**。
4. 保留这次真实结果页，记住运行时间，录制时再切回它展示。
5. 如果你这次运行失败，先修正环境/请求顺序，不要照着脚本说“全部通过”。

**B. 准备后续现场 PUT：**

完整回归最后会删除自己的测试资源并退出登录，所以不能直接点击 PUT 请求。

在录制前，单独选择 `3. Protected CRUD` 中 **CRUD 01 至 CRUD 15**，按顺序运行这 15 个请求，**停在 `CRUD 15 Owner creates comment` 后**。

- 不选 `CRUD 15a` 及后续请求。
- 这一步私下重新登录、注册两个演示用户，并创建独立的测试 release、track、comment。
- 此时 `created_*` 变量已自动保存；录制时可以直接演示完整 PUT。
- 这会让录制库暂时比源数据多 **1 个测试 release**。若列表显示 10,001，这是正常的：提交的源数据是 10,000 条，额外一条是你刚创建的演示资源。
- 不手改原始 `release_id`；公开读请求使用源数据 ID，写入演示使用 `created_release_id`。
- 录制时展示测试总览，应选回 **A 步那次完整 94 请求运行**，不是 B 步的 15 请求准备运行。

---

## 三、五分钟分镜与英文口播

> 下表是节奏目标，按你的实际语速试录。英文参考约 490 词，可按约 115–125 词/分钟练习，并在请求加载时继续说明。若语速较慢，先精简重复读取说明，不要删掉关键代码解释。目标结束时间约 4:50，以实际试录为准。

| 时间 | 画面与操作 | 要证明什么 |
|---|---|---|
| 0:00–0:35 | 项目标题、数据说明或结构示意 | 领域、数据来源、三层结构、演示评论 |
| 0:35–1:05 | Postman：Read 02、Read 07、Read 09 | 公开读、分页、嵌套资源、复合筛选 |
| 1:05–1:35 | Postman：Read 15 | 推荐分数、具体理由、源唱片排除 |
| 1:35–2:20 | Postman：CRUD 06、07、15d、15e、15g | 401/403、完整 PUT、重复无变化、子资源保留 |
| 2:20–2:35 | 录前完成的完整 Runner 结果页 | 真实 94 请求、358 通过、零失败 |
| 2:35–3:15 | `recommendations.py` | 集合交集、加权分数、精确标签和理由 |
| 3:15–3:40 | `common.py` 的 `paginated` | `$facet`、分页、稳定排序 |
| 3:40–4:10 | `writes.py` 的 PUT | 九字段、保留子树、幂等、无 upsert |
| 4:10–4:40 | `mutations.py` 的 `save` | revision 条件更新、409、嵌入模型代价 |
| 4:40–4:50 | 回到项目或测试总览 | 简洁总结 |

### 片段 1：应用与数据集（0:00–0:35）

**画面**：项目标题和三层关系，别花时间翻文件夹。

英文参考：

> This is my Vinyl Record Discussion API. It lets users browse release editions and tracks, add comments, and find similar editions. The source is Discogs' official release dump. The submitted dataset contains ten thousand editions and nearly fifty thousand tracks. Comments are generated demonstration data, explicitly marked with is_demo. The capped sample is not representative of the whole music market.

**你要理解**：

- “edition”是发行版本，同一专辑可以有不同发行记录。
- 源数据缺失值保持缺失，没有编造年份或时长。
- 不要说“十万真实用户评论”或“代表全球市场”。

### 片段 2：公开读取与复合筛选（0:35–1:05）

按顺序点开并 Send：

1. `Read 02 Releases and discover IDs`：显示 `data`、`pagination`、`track_count`。
2. `Read 07 Comment detail`：显示此前自动发现的评论，以及 `is_demo: true`。
3. `Read 09 Combined genre and text filter`：显示 URL 筛选参数与返回结果。

**前提**：录前已经完整运行过读取流程，Read 02–07 所需源 ID 已发现。不要第一次只点击 Read 07。

英文参考：

> Reading is public. Lists return pagination information and counts instead of copying every nested track and comment. The resource hierarchy is release, track, then comment. Here is the demonstration flag. Filters can be combined. Search input is escaped as literal text; that prevents regex injection, but does not guarantee an indexed or faster query.

**提醒**：不要沿用旧脚本“regex 转义后就不会扫描”的说法，转义不是索引性能保证。

### 片段 3：新增相似推荐（1:05–1:35）

Send：`Read 15 Explainable similar release editions`。

把画面停在同一个推荐结果的：

```text
id
score
reasons.genres
reasons.styles
```

再指出 `meta.algorithm`、`meta.weights` 或源 ID。

英文参考：

> This endpoint returns similar release editions with explicit reasons. Each distinct shared genre adds one point, and each shared style adds two. The response lists the labels that produced the score, excludes the source release, and supports candidate filters and a minimum threshold. This is metadata overlap, not personalised prediction. Demonstration comments never affect the score.

可以根据屏幕实际结果算一次：

```text
score = reasons.genres 的数量 + 2 × reasons.styles 的数量
```

例如一个共享 genre、两个共享 style 就是 5 分。**这只是算例，不要假设你的第一条一定是 5 分。**无匹配时返回空列表是正确行为，不会塞入任意“热门”结果。

### 片段 4：权限与完整 PUT（1:35–2:20）

使用前面已经准备好的独立测试资源，依次 Send：

| 请求 | 应显示 |
|---|---|
| `CRUD 06 Anonymous create denied` | **401** |
| `CRUD 07 Ordinary metadata create denied` | **403** |
| `CRUD 15d Replace complete release metadata` | **200**，完整替换可写元数据，`track_count` 仍为 1 |
| `CRUD 15e Repeat identical PUT is a no-op` | **200**，`Idempotent replay including timestamps` 通过 |
| `CRUD 15g PUT preserves track and comment` | **200**，原曲目与评论仍存在 |

在 PUT 请求中可以短暂展示 JSON 的字段名；不要打开认证请求的密码或 JWT 响应。

英文参考：

> Anonymous writes return 401. An authenticated ordinary user cannot change catalogue metadata and receives 403. Login uses bcrypt password checks and JWTs; comment changes require ownership or an administrator. This administrator PUT replaces all nine writable metadata fields. IDs, provenance and children are preserved. Repeating the identical request leaves the response and timestamps unchanged. The following GET confirms that the track and its comment survived.

**不要跳错请求**：

- `CRUD 15d` 是完整 PUT，`CRUD 10` 是部分 PATCH。
- 不要重新发送 `CRUD 01`，它会清空并初始化 `created_*` 变量，导致当前资源链丢失。
- 此处不需要重新登录；前置步骤已完成，而且登录响应含令牌，不适合展示。

### 片段 5：测试结果（2:20–2:35）

切回录前的 **完整 94 请求** Runner 结果页，保持请求数与断言通过数清楚可见。

英文参考：

> This is the full regression run from before recording: ninety-four requests, three hundred and fifty-eight passed assertions, and no failures.

- 不必现场重跑 pytest 或全部 Runner。
- 如果录屏展示的是之前保存的真实结果，就如实说“before recording”，不要假装正在现场运行。
- 94 是**请求数**，358 是**断言数**，361 是 **pytest 测试数**，不要混用。
- 当前 Postman 套餐限制原生运行 JSON 导出；展示真实结果页即可，不必为录像购买或尝试绕过限制。

### 片段 6：讲解推荐算法（2:35–3:15）

打开 `vinyl_api/recommendations.py`，依次指向：

1. `similarity_pipeline` 中排除源 ID 的 `$match`。
2. `shared_labels` 中的 `$setIntersection`、`$literal`、`$sortArray`。
3. `$size`、`$multiply`、`$add` 和 `min_score` 的后续过滤。

英文参考：

> The aggregation first filters candidates and excludes the source. Set intersection removes duplicate labels before scoring. I retain exact source spelling and sort the reasons deterministically. Literal protects labels beginning with a dollar sign from being interpreted as field references. Weighting styles more strongly is an explainable design choice, not a measured recommendation accuracy claim. A learned model would need genuine preference data that this dataset does not provide.

**不要逐行念代码**：讲清输入、处理、输出，以及为什么不用“从评论推断偏好”。

### 片段 7：分页与一致的查询输入（3:15–3:40）

打开 `vinyl_api/common.py` 的 `paginated`，指出 `$facet` 的两个分支：

```text
metadata → count
 data    → sort → skip → limit → project
```

英文参考：

> This shared helper uses facet to calculate the matching count and result page from the same aggregation input, rather than issuing separate count and find queries. A secondary ID sort breaks ties. This improves deterministic pagination, but does not create a cross-request database snapshot or eliminate changes between page requests.

**理解边界**：不能说“用了 `$facet`，所有并发读取就绝对一致”。

### 片段 8：PUT 与幂等（3:40–4:10）

打开 `vinyl_api/writes.py` 的 `replace_release_metadata`。

英文参考：

> PUT requires all writable fields, while PATCH accepts a subset. After validation, the code compares normalised metadata. An identical payload returns without writing. Otherwise, it copies the existing release and changes only editable fields, preserving the embedded children. It never upserts: a missing release returns 404.

要能自己说出九个字段：

```text
title, artists, formats, year, released, country, genres, styles, labels
```

### 片段 9：并发保护与模型代价（4:10–4:40）

打开 `vinyl_api/mutations.py` 的 `save`，指向：

```python
replace_one({"_id": original["_id"], "_api_revision": expected}, candidate)
```

英文参考：

> Writes also match the revision read earlier. If another request has changed the document, the replacement does not silently overwrite it; the API returns a conflict. Embedding keeps the hierarchy together, but rewriting a growing release costs more and is bounded by MongoDB's document-size limit. Separate collections would be an alternative for much larger discussions.

补充理解：

- `_api_revision` 是内部并发版本，不需要在公开 API 响应里显示。
- 查找条件含旧 revision，是 compare-and-swap 思路。
- 并发修改导致 **409**；若资源已被删除则可以是 **404**。
- BSON 大小检查和曲目/评论上限是保护措施，不代表生产规模性能已验证。

### 片段 10：结束（4:40–4:50）

英文参考：

> Overall, the API combines nested CRUD, permissions, aggregation and explainable recommendations, with explicit validation, test evidence and documented limitations.

到这里结束。**不需要在结尾逐份展示所有提交文件或朗读自评分数。**

---

## 四、可提前备好的屏幕清单

### Postman 标签

```text
Read 02 Releases and discover IDs
Read 07 Comment detail
Read 09 Combined genre and text filter
Read 15 Explainable similar release editions
CRUD 06 Anonymous create denied
CRUD 07 Ordinary metadata create denied
CRUD 15d Replace complete release metadata
CRUD 15e Repeat identical PUT is a no-op
CRUD 15g PUT preserves track and comment
完整 94 请求 Runner 结果页
```

### VS Code 标签

```text
vinyl_api/recommendations.py  → shared_labels / similarity_pipeline
vinyl_api/common.py           → paginated
vinyl_api/writes.py           → replace_release_metadata
vinyl_api/mutations.py        → save
```

优先使用函数搜索或代码折叠；提前停在需要的位置，录制时不要大幅滚动寻找。

---

## 五、遇到问题时怎么处理

| 问题 | 检查 / 处理 |
|---|---|
| 连接失败 | API 终端是否还开着；环境端口是否与 `--port` 一致；不要继续使用已清理的旧临时服务 |
| PUT 返回 401 | 可能完整测试已退出登录；录前重新执行 CRUD 01–15 的准备流程，不要在录屏中展示登录令牌 |
| PUT 返回 403 | 用的是普通用户 token；使用测试集合中预设的管理员 PUT 请求 |
| PUT 返回 404 | 没准备 `created_*` 链，或误点 CRUD 01 清空了变量；停止录像后重新准备 |
| 重复 PUT 的测试失败 | 是否先运行了 15d，或中间插入了修改请求；15d 与 15e 应连续演示 |
| 录制库总数是 10,001 | 是录前创建的独立测试 release，源导出仍是 10,000；不要假报现场总数 |
| 推荐筛选结果为空 | 可能阈值/筛选过严，空结果是合理行为；优先用 Read 15 的预设示例，不编造推荐 |
| 全部测试不是 94 请求 | 可能选错集合、漏选文件夹，或使用了旧导入版本 |
| Runner 总览只显示 15 请求 | 那是 PUT 前置准备；切回完整回归的 94 请求运行 |
| 视频接近 5 分钟 | 先删空白等待和重复读操作，不要删代码解释；不要通过加快到听不清来硬塞内容 |

---

## 六、录完后的收尾与检查

### 清理演示资源

完成录制后，可以在同一会话、变量仍完整时，按原顺序执行 **CRUD 16 至 CRUD 34**，完成剩余权限检查、演示资源级联删除与退出登录。

- 不先重新执行 CRUD 01，否则旧 `created_*` ID 会被覆盖。
- 只删除这次自己创建的资源，不批量清理源数据。
- 注册的测试用户可能保留，因为 API 没有用户删除端点；不要为此随意删除数据库。
- 关闭录制用 API 时，在它自己的终端按 Ctrl+C 即可，不要结束其他进程。

### 视频自检

- [ ] 总时长不超过 5:00，最好约 4:50。
- [ ] 能听清自己的声音，看清返回状态、JSON 和关键代码。
- [ ] 明确介绍应用领域和数据来源。
- [ ] 展示 Postman 实际响应，而不是只有 PDF 或截图幻灯片。
- [ ] 展示代码并解释至少推荐算法、分页、PUT/并发保护的设计原因与代价。
- [ ] 没把演示评论当真实反馈，没把发行版本数当唯一专辑数。
- [ ] 结果来自真正运行；没有把历史 77 请求结果说成最新版。
- [ ] 没有密码、完整令牌、私密环境、通知或聊天弹窗入镜。
- [ ] 视频和最终 `submission/candidate/` 版本一致。

### 准确数字备查（不必全部念）

| 项目 | 最新已验证值 |
|---|---:|
| 源发行版本 | 10,000 |
| 曲目 | 49,594 |
| 明确演示评论 | 99,164 |
| 已知非空国家 | 43 |
| genre / style 标签 | 15 / 266 |
| 缺失年份的发行版本 | 137 |
| 缺失国家的发行版本 | 10 |
| 缺失时长的曲目 | 19,059 |
| API 操作 / Blueprint | 25 / 5 |
| pytest | 361 通过，零失败/跳过 |
| 最新完整 Postman / Newman | 94 请求，358 断言通过，零失败 |

这些数字来自已验证的提交快照；录制库新增的测试资源和用户会改变现场计数，不要把快照数字硬说成当前每一刻的实时总量。

**最终原则：少而清楚地证明你理解并运行了自己的项目，比赶着点完所有请求更重要。**
