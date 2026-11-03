# 第三阶段：受权限保护的三层 CRUD 已实现

公开 GET 和已有 PATCH 不变；现有 10 个写操作（POST/PUT/PATCH/DELETE），其中新增唱片元数据 PUT。需要 `Authorization: Bearer <token>`，登录方法见 AUTHENTICATION.md。

## 写接口与权限

统一前缀 `/api/v1`：

| 方法 | 路径 | 权限 | 成功 |
|---|---|---|---|
| POST | /releases | 管理员 | 201 + Location |
| PATCH | /releases/{rid} | 管理员 | 200 |
| PUT | /releases/{rid} | 管理员 | 200；完整可写元数据替换 |
| DELETE | /releases/{rid} | 管理员 | 204，无 Body |
| POST | /releases/{rid}/tracks | 管理员 | 201 + Location |
| PATCH | /releases/{rid}/tracks/{tid} | 管理员 | 200 |
| DELETE | /releases/{rid}/tracks/{tid} | 管理员 | 204，无 Body |
| POST | /releases/{rid}/tracks/{tid}/comments | 登录用户，包括管理员 | 201 + Location |
| PATCH | /releases/{rid}/tracks/{tid}/comments/{cid} | 本人或管理员 | 200 |
| DELETE | /releases/{rid}/tracks/{tid}/comments/{cid} | 本人或管理员 | 204，无 Body |

**PATCH 部分更新**保留未提交字段；新增 **PUT 完整可写元数据替换**，九个可写字段必须全部提交，省略任何一个都返回 400；清空使用显式 null 或 []。PUT 不覆盖 ID、来源信息、服务端管理字段或单独管理的 tracks/comments；对象不存在返回 404，不自动创建。相同归一化元数据重复 PUT 为无写入的幂等操作，不改变 updated_at 或内部版本。POST/PUT/PATCH 用 application/json；DELETE 的 Body 必须 none。完整 PUT 示例见 `docs/PUT.md`。错误返回 JSON：401 未登录/令牌无效，403 无权，400 输入错误，404 对象缺失/父子组合错误，409 重复曲目或写冲突，413 超大请求/文档，415 类型不正确。

## 唱片元数据

POST 必须 title、artists、formats。示例只用于创建自己的测试记录，不代表真实 Discogs 元数据：

```json
{
  "title": "My API Test Vinyl",
  "artists": [{"name": "Test Artist"}],
  "formats": [{"name": "Vinyl", "quantity": null}],
  "year": null,
  "country": null,
  "genres": ["Electronic"],
  "styles": []
}
```

可写字段：title、artists、formats、year、released、country、genres、styles、labels。

- title 最多 500 字；artists 1–20 个对象，name 必填，discogs_artist_id 可选正整数或 null。
- formats 1–10 个对象，name 必须 Vinyl，不能混 CD；quantity 可选 1–100 整数或 null；可附 descriptions 文本列表与 nullable text。
- year 是 1800–2100 的整数或 null，不能传布尔/字符串。
- released 是 YYYY / YYYY-MM / YYYY-MM-DD 或 null。零月/零日显式表示未知，保留 Discogs 习惯；已知日期检查日历。year/released 同时已知必须一致；更新年份时必要时同时更新或清空 released。
- country 可为 null；genres/styles 各最多 50 项，不接受大小写等价的重复值；labels 最多 50 个 name/catalogue_number 对象。
- 新发行版本从空 tracks 开始，之后逐首创建曲目。未知年份、地区和时长不补造。
- 新记录 source.provider=application、discogs_release_id=null，明确不冒充官方快照。不能从请求设置 source、Discogs 发行 ID、seed_namespace、创建者或内部版本。
- 编辑已有源唱片时保留原始 source/Discogs ID，metadata_modified=true 表示当前音乐资料已经修改；source 是来源追溯，不是对编辑后内容的真实性背书。原始 JSON/XML 文件不修改。

## 曲目

POST 必须 title、position，示例：

```json
{"title": "My Test Track", "position": "B(d)", "duration_seconds": 285}
```

可写 title、position、order、duration_seconds。position 是最多 32 字的非空原样文本，不限定 A1/B1；支持 AA1、B(d) 等。order 可选 1–1,000,000 整数，省略时接在现有最大序号后；同一发行版本不能重复序号或大小写等价的位置，冲突 409。删曲目不重新编号剩余曲目。

duration_seconds 可为 null 或 0–86400 秒，提交时同步显示为 M:SS；例如 285 → 4:45，null → 两个时长字段均 null。不直接提交 duration 文本，以免两种表示矛盾；未提交秒数则保留原来源的时长文本。最多 1,000 首曲目/发行版本。

## 评论与归属

POST/PATCH 仅接受：

```json
{"text": "My test listening comment"}
```

正文 1–1000 字，不允许空白、NUL 或非法 UTF-8。作者 ID/用户名来自已验证的 JWT 对应账户，created_at 由服务器生成；请求不能设置作者、ID、时间或 is_demo。

API 创建的评论 is_demo=false，表示不是种子生成，不表示已经验证为真实听众意见。已有种子评论编辑时保留 is_demo=true 和作者/创建时间；若新正文未带 [DEMO]，服务器补上这个前缀，避免隐藏原演示来源。最多 1,000 条评论/曲目。

- 用户只能修改/删除自己的评论，其他用户 403。
- 管理员可以审核全部评论，但不能通过修改正文改变作者身份。
- 路径必须是正确的唱片→曲目→评论组合，不能跨父记录修改。
- DELETE 曲目原子移除其 comments；DELETE 发行版本原子移除所有 tracks/comments；不删除用户账户。

## 并发与文档限制

每次嵌套更新读取当前文档、保留未修改内容，提交时以内部根版本 compare-and-swap 做单文档原子替换。另一 API 请求先提交时，旧快照返回 409，不静默覆盖它。冲突后重新读取再决定是否重试；不能盲目重发 POST。

这是 API 内的并发保护，不是历史版本存储，也不能检测绕过 API 且不更新版本的 Compass/外部直接编辑。不实现客户端 If-Match/ETag 协议。新增字段的 BSON 文档大小提交前检查，必须低于 16 MiB；请求受全局 64 KiB 上限约束。内部版本、创建者/更新者和种子标记不进入公共响应。

## 已执行的验证

本节下方的阶段数字属于历史记录。当前新增 PUT 的 50 项集成测试全部通过；完整回归以 `dev/cw1_review/final_pytest.xml` 和候选目录中的最新报告为准。Postman CRUD 文件夹现为 42 请求，完整集合 94 请求（其中增加九个相似唱片读取检查）；包含完整替换、重复幂等、权限、缺字段、来源注入、持久化和子树保留检查。

```powershell
D:\Python\python.exe -m pytest -q
D:\Python\python.exe dev\smoke_write_api.py
```

- CRUD 阶段 187/187 辅助测试通过：新增 CRUD 66 项＋原有 121 项，无跳过。后续加入聚合后当前完整 223/223 通过，CRUD 同步回归，见 STATISTICS.md。
- 真实 HTTP CRUD 30/30，认证回归 16/16，公开查询回归 13/13。
- 写入/级联/并发测试仅在随机命名的全新、带本次专属标记的临时数据库运行。测试前后 cw1_vinyl 所有集合指纹相同；临时库与 HTTP 服务器已清理。
- 验证三层 CRUD 持久化、Location、204 空 Body、管理员/本人/他人权限、作者注入、不可变字段、部分更新、日期/数值/Unicode/JSON校验、曲目重复、文档/数量限制、父子错误、级联、撤销 token 拒绝写入和并发冲突不覆盖。
- CRUD 阶段报告：write_api_validation.json、write_api_pytest.xml、write_api_smoke_results.json；当前完整报告是 statistics_api_validation.json 和 statistics_api_pytest.xml。

Postman：CRUD 请求现已并入 `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json` 的 `3. Protected CRUD` 文件夹（34 请求）。**Test Suite 已实际执行 Runner 并导出**：77 请求 / 127 断言 / 0 失败，证据文件 `postman/*postman_test_run.json`。不把 pytest/urllib 当 Postman 证据。

该集合必须先提供本机私有管理员密码，创建两个新普通测试账户并保留；只创建、修改、删除本轮新建的测试发行版本，不使用原始样本 ID。中断可能留下测试记录，不能用清空数据库恢复。详见 postman/README.md。

音乐类别计数和评论活跃度聚合已完成，见 STATISTICS.md。下一阶段：实际执行/整理 Postman 测试。正式提交导出应包含运行后的完整应用数据；初始种子快照不是最终数据库。
