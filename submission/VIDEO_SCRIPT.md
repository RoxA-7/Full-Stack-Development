# CW1 视频分镜脚本（5 分钟上限）

> COM661 Full Stack Strategies and Development — Assignment 1
> 项目：COM661 Vinyl Record Discussion API
> **硬性限制：5 分钟。** 超出部分导师有权不看、不评分（Specification 第 50-61 行）。
> **目标时长 4:40–4:50**，留安全余量。

---

## 录制前准备清单

**必须全部就位，否则录到一半会卡：**

- [ ] Flask 已启动：`D:\Python\python.exe app.py`（终端保持开着，**不要关**）
- [ ] 验证：浏览器打开 `http://127.0.0.1:5001/api/v1/health` 返回 200
- [ ] MongoDB 已运行（`.\dev\start_mongodb.ps1`）
- [ ] Postman 打开，导入 **`COM661_Vinyl_API_Test_Suite.postman_collection.json`**（一个集合，含 4 个文件夹）
- [ ] Postman 环境选好：**`CW1 Vinyl - PRIVATE LOCAL`**（`3. Protected CRUD` 文件夹需要管理员凭据）
- [ ] VS Code 打开项目，字号调大到**录制后能看清**（建议 16pt）
- [ ] 关闭微信/QQ/邮件通知
- [ ] 关掉与作业无关的标签页和窗口

**屏幕布局建议**（切窗口浪费时间）：

| 段落 | 全屏什么 |
|---|---|
| 第一段 | 浏览器或 PPT（数据说明） |
| 第二段 | Postman |
| 第三段 | VS Code |

---

## 整体结构（对应 Specification 第 46-48 行的三项要求）

| 段落 | 时长 | 内容 | 对应要求 |
|---|---|---|---|
| 第一段 | 0:00–1:10 | 应用领域与数据集 | (i) introduces your application area and dataset |
| 第二段 | 1:10–3:10 | Postman 演示 API | (ii) demonstrates your API in use with Postman |
| 第三段 | 3:10–4:50 | 代码走查（重点讲最复杂的部分） | (iii) walkthrough of your code |

> **Specification 第 81-84 行**特别要求：代码走查要"demonstrating in-depth understanding of the **most complex aspects** of code"。所以第三段**不要逐行念代码**，重点讲下面标注的 4 个难点。

---

# 第一段：应用领域与数据集（0:00–1:10，约 70 秒）

**画面**：全屏浏览器，打开 `data/expanded/扩容验证说明.md` 或数据验证报告

### 台词

> "This is the **Vinyl Record Discussion API**. It is a back-end REST API for a catalogue of vinyl record releases and the tracks on them, where registered users can post listening comments on individual tracks.
>
> The domain question it answers is: *given a vinyl record, what is on it, and what do listeners say about each track?*
>
> **The dataset comes from Discogs' official data dump** — the 2026-10-01 release snapshot, which is published under CC0. I did not use the Yelp dataset, which the module material explicitly forbids.
>
> I streamed the compressed dump, filtered for **pure vinyl formats only**, and collected **10,000 release editions**. That gives me **49,594 nested track records** across **44 countries**, **15 genres** and **266 styles**, with release years from 1956 to 2010.
>
> Two things I want to be honest about. First, the sample is **not random** — it takes qualifying records in dump order with a per-genre cap, so there is still some skew. Second, **Discogs does not supply comments.** So the third level — the listening comments — is **generated demonstration data**, and all 99,164 of them carry `is_demo: true` so they can never be mistaken for real user opinion.
>
> I also had to grow the dataset without breaking what already worked: the expansion is **append-only**. The original 1,500 records stayed byte-identical and 8,500 new ones were inserted, with the script refusing to drop, delete or replace anything.
>
> Where source data is missing, I left it null rather than inventing it: 137 releases have no year, 10 have no country, and 19,057 tracks have no duration."

**画面动作**：
- 0:00–0:20 停在标题
- 0:20–0:45 鼠标划过高亮 **10,000 / 49,594 / 44 / 15 / 266**
- 0:45–1:00 指到 `is_demo` 那句
- 1:00–1:10 指向缺失值那段

**⚠️ 不要说**："数据很大很全" —— 诚实说明是限额样本、非随机，反而加分。

---

# 第二段：Postman 演示 API（1:10–3:10，约 120 秒）

**画面**：全屏 Postman

> **集合结构（重要）**：演示用**一个**集合 —— `COM661 Vinyl API - Test Suite`，里面分 4 个文件夹：
> `1. Read Queries (public)`、`2. Authentication`、`3. Protected CRUD`、`4. Statistics (public)`。
> 请求名前缀对应文件夹：`Read 01…14`、`Auth 01…16`、`CRUD 01…34`、`Stats 01…13`。

### 2.1 三层读操作（1:10–1:50）

**动作**：展开 `1. Read Queries (public)`，依次点开并 Send

| 顺序 | 请求 | 屏幕上要出现什么 |
|---|---|---|
| 1 | `Read 01 Health` | `200`，数据库连接正常 |
| 2 | `Read 02 Releases and discover IDs` | 唱片列表 + 分页信息 |
| 3 | `Read 03 Release detail` | 单张唱片（**不含完整 tracks 数组**） |
| 4 | `Read 05 Track detail` | 单首曲目 |
| 5 | `Read 07 Comment detail` | 单条评论，带 `is_demo: true` |

### 台词

> "Reading is public. Here is the health check, then the release list. Notice the response is **paginated**, and the release document deliberately **does not embed the whole track array** — it returns a `track_count` instead, and tracks are fetched from their own sub-resource. That keeps list responses small.
>
> Following the IDs down, this is a single track, and this is a single comment on it. You can see the `is_demo: true` flag on the comment."

### 2.2 复合筛选与分页（1:50–2:20）

**动作**：仍在 `1. Read Queries (public)` 里，依次跑 `Read 09 Combined genre and text filter`、`Read 10 Invalid page size`（返回 **400**）、`Read 11 Invalid resource ID`（400）、`Read 14 Regex characters are literal`

> ⚠️ **不要手动改 URL 里的 ID** —— 集合的 ID 变量是从前面请求的响应里自动捕获的，手改会让后面的请求 404。要演示筛选就按顺序跑预设好的请求。

**台词**：

> "The list endpoints support **compound filtering** — genre, style, country, year range and text search — combined with **sorting and pagination**. Text search is treated as a literal string, not a regular expression, so a user cannot inject a regex or cause a costly scan. Here is request 14 proving that, and request 10 showing that an out-of-range page size is rejected with **400** rather than silently clamped."

### 2.3 认证与权限（2:20–2:55）★ 评分重点

**动作**：展开 **`2. Authentication`** 和 **`3. Protected CRUD`** 两个文件夹

| 顺序 | 请求 | 期望 |
|---|---|---|
| 1 | `CRUD 06 Anonymous create denied` | **401** |
| 2 | `CRUD 07 Ordinary metadata create denied` | **403** |
| 3 | `CRUD 02 Register owner` | **201** |
| 4 | `CRUD 03 Login owner` | **200**，拿到 JWT |
| 5 | `CRUD 16 Other user cannot edit comment` | **403** |
| 6 | `CRUD 21 Owner deletes comment` | **204** |

（`2. Authentication` 文件夹里也有注册/登录/退出/重放拒绝的完整流程，时间够就顺带跑 `Auth 03 Register ordinary account` → `Auth 06 Login` → `Auth 11 Replay of logged-out token rejected`。）

**台词**（这是 *Use of individual user accounts and appropriate authentication* 25% 的评分点）：

> "This is the permission model. **Anonymous writes are rejected with 401. A logged-in ordinary user trying to change catalogue metadata gets 403**, because only administrators may maintain releases and tracks.
>
> Logging in returns a **JWT with a one-hour expiry**, issued after a **bcrypt** password check. Registration deliberately **cannot grant an administrator role** — that is tested as a negative case.
>
> And ownership is enforced: a logged-in user **cannot edit another user's comment** — 403 — while the comment's own author can delete it, which returns **204 with no body**."

### 2.4 级联删除与聚合（2:55–3:10）

**动作**：`CRUD 28 Delete ONLY this created release`（204）→ `CRUD 30 Track is absent`（404）→ 展开 **`4. Statistics (public)`** 跑 `Stats 02 Genre counts and overlapping membership totals`

**台词**：

> "Deleting a release **cascades** — its tracks and their comments are gone, which is why the follow-up GET returns 404. And these are the **aggregation endpoints**: releases counted per genre, and releases ranked by discussion activity. The comments being demo data is stated in the response itself."

---

# 第三段：代码走查（3:10–4:50，约 100 秒）

**画面**：全屏 VS Code

> **只讲下面 4 个难点。不要念代码。** 每讲一个，鼠标框选关键那几行。

### 3.1 三层嵌套与聚合穿透（3:10–3:40）★ 数据库功能 25%

**打开** `vinyl_api/catalogue.py` 第 33-40 行

```python
return [{"$match": {"_id": rid}}, {"$unwind": "$tracks"}, ...]
```

**台词**：

> "The data model is **three levels deep** — release, then an array of tracks, then each track has an array of comments. To read a single nested comment I cannot use a simple find; I use an **aggregation pipeline that unwinds twice**, first the tracks array and then the comments array, filtering by parent ID at each level.
>
> **The alternative** would be separate top-level collections with lookups, which is more normalised. I chose embedding because a track comment is **never read without its track**, and embedding avoids a join on the hottest read path. The cost is that a comment document carries no record of which track it belongs to — that comes from the pipeline."

### 3.2 `$facet` 一次查询拿两件事（3:40–4:05）★ 超出课程材料

**打开** `vinyl_api/statistics.py` 第 13-17 行

```python
return {"$facet": {"scope": scope_stages, "data": [*row_stages, ...]}}
```

**台词**：

> "This is the part I am most pleased with. The response needs **both** the total number of matching documents *before* pagination **and** the current page of results. The obvious approach is two separate queries — but that means the total and the page can disagree if data changes in between.
>
> Instead I use **`$facet`**, which runs both branches **inside a single aggregation**, so the count and the page are guaranteed to be consistent. The pipeline has to repeat the row transformation in each branch, because **MongoDB forbids nesting `$facet` inside `$facet`** — that is a constraint I hit and had to design around."

### 3.3 PATCH 部分更新（4:05–4:25）★ 课程材料明确留白

**打开** `vinyl_api/validation.py` 或 `mutations.py` 的允许字段逻辑

**台词**：

> "The module material updates a whole document — you must send every field or you lose it. I implemented **PATCH with partial update**: only the fields present in the request body are changed, and **unknown fields are rejected rather than silently ignored**. This is one of the gaps the API Development Hints document explicitly leaves open for students."

### 3.4 并发冲突 409（4:25–4:45）★ 超出课程材料

**打开** `vinyl_api/mutations.py` 第 45-68 行（`revision()` 和 `save()`）

```python
result = database().releases.replace_one(
    {"_id": original["_id"], "_api_revision": expected}, candidate)
if not result.matched_count:
    conflict(original["_id"])
```

**台词**：

> "Finally, concurrency. Each release carries an internal revision stamp called **`_api_revision`**. An update writes back with a **conditional `replace_one`** that only matches **if the stored revision still equals the one the client read**. If another write got there first, the revision has moved, **nothing matches, and the update is rejected with 409** — instead of silently overwriting the other client's change.
>
> **The alternative** is pessimistic locking, which MongoDB does not offer natively at document level, or last-write-wins, which loses data silently. Optimistic concurrency costs one extra field and one extra filter condition, and it is not covered in the module material."

### 收尾（4:45–4:50）

> "The back end runs to **236 passing pytest tests** and **127 Postman assertions**, all passing in a single run of the test suite. Thank you."

---

# 录完后必须做的事

- [ ] **检查总时长** —— 超过 **5:30** 就必须重录（+10% 容错到 5:30，再长导师停止评分）
- [ ] 确认全程**没有出现真实密码**（Postman 环境里的密码不要展开）
- [ ] 确认画面里**没有聊天记录、没有其他同学的项目、没有无关文件**
- [ ] 导出为 **MP4**，文件名建议 `CW1_Video.mp4`
- [ ] 上传前再完整看一遍

---

# 常见失分点（自查）

| 风险 | 怎么避免 |
|---|---|
| 只念代码，没讲"为什么" | 每个难点都说了**替代方案和取舍**（脚本里已写） |
| 视频超时 | 严格按段落掐表，宁可少讲一个请求 |
| 只演示顺利路径 | 第二段有 **401 / 403 / 400 / 404 / 409** 负面测试 |
| 说数据"很大" | 诚实说明是**限额样本、非常随机** |
| 假装评论是真实用户 | 明确说 **is_demo=true 是生成的** |

---

# 时间掐表速查

| 时间点 | 应该在哪 |
|---|---|
| 0:00 | 开始介绍应用 |
| 0:45 | 讲完数据集规模 |
| 1:10 | **切到 Postman** |
| 2:20 | 进入认证演示 |
| 3:10 | **切到 VS Code** |
| 3:40 | 讲完聚合穿透，进入 $facet |
| 4:25 | 进入并发控制 |
| 4:50 | 结束 |

**建议**：先完整试录一遍不看表，看实际落在哪个时间点，再调整语速。
