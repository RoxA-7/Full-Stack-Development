# 聚合统计：已实现，公开只读

不需要 JWT；不修改数据库、不连接 Discogs。默认根地址：`http://127.0.0.1:5001/api/v1`。

## 1. 音乐类别发行数量

`GET /stats/genres`

返回 `{data, pagination, meta}`，每条 data 是 `{genre, release_count}`。

- 数的是发行版本，不是不同专辑、销量或市场份额。
- 每个发行版本对同一个原始类别标签最多计一次；多类别发行对每个类别都计一次，所以各类别之和可超过总发行数。
- 保留标签原拼写/大小写，不把不同大小写标签合并。空/缺失类别在 meta.scope.releases_without_genres 中计数，不编造 Unknown 类别。
- 默认 release_count desc，并以原始类别标签 asc 打破并列；sort 支持 release_count、genre，direction 支持 asc/desc。
- meta.scope 包含 matched_releases、releases_without_genres、genre_memberships。总量不受当前页面大小影响。
- genre 筛选选择符合条件的**发行版本**，之后统计这些发行版本的全部类别，不只显示输入的那一个类别。

例：`/stats/genres?country=UK&year_min=1990&year_max=2000&per_page=5`。

## 2. 发行版本讨论活跃度

`GET /stats/comment-activity`

把每个发行版本下面所有曲目的选中评论加总，按 comment_count desc 排序，并以发行版本 ID asc 打破并列。每条包含：

- id、title、artists、year、country、track_count。
- comment_count：本次选中的全部评论数量。
- demo_comment_count：选中且 is_demo=true 的评论。
- api_comment_count：选中且 is_demo=false 的评论；表示 API/非种子来源，不表示已经验证的真实听众意见。
- unlabelled_comment_count：选中但标记缺失、null 或无效的评论。0 不等同于布尔 false。
- commented_track_count：至少有一条选中评论的曲目数。
- latest_comment_at：选中评论的最新**创建时间**，UTC Z；不从 ObjectId 推断。缺失或非 BSON 日期不用于比较；无有效日期时为 null。编辑正文不改创建时间。

始终有：comment_count = demo_comment_count + api_comment_count + unlabelled_comment_count。不会因一个发行版本拥有多个类别而重复累加评论。

额外参数：

| 参数 | 默认 | 含义 |
|---|---|---|
| include_demo | true | true 包含所有评论并明确分类；false **仅选择明确 is_demo=false**，不把未标记评论冒充真实意见 |
| min_comments | 1 | 0–1,000,000；默认不显示零评论发行；传 0 保留安静的发行版本和无曲目的发行版本 |
| sort | comment_count | comment_count、commented_track_count、latest_comment_at、title、id |
| direction | desc | asc 或 desc；空日期升序排前、降序排后，依 MongoDB 排序规则 |

例：`/stats/comment-activity?include_demo=false&min_comments=0&per_page=5`。

meta.scope 的 matched_releases 和四种评论总量是在发行筛选及 include_demo 之后、**min_comments 和分页之前**计算的。pagination.total 才是满足 min_comments 的发行数量。选中评论数很少的发行版本可以不进入排行榜，但仍属于筛选范围的 scope 总量。

## 共同参数及错误

- page 默认 1，范围 1–1,000,000；per_page 默认 10，范围 1–100。
- 与唱片列表共用筛选：q、title、artist、genre、style、country、year 或 year_min/year_max。文本按字面匹配，不执行用户正则；类别/国家完整值不区分大小写。
- year 1800–2100；year 不得与 year_min/year_max 混用。年份缺失不编造，也不会匹配数值年份范围。
- 未知/重复参数、无效值 400；空结果/超出最后一页 200 空数组；写方法 405；数据库不可用 503，响应不泄露内部信息。
- 输出使用字段白名单，不返回评论正文、账户、密码哈希、内部版本、创建者或种子标记。
- 统计为实时聚合，没有单独缓存表。通过 API 新增/删除评论、级联删除曲目/发行后，下次查询反映变化。

## 当前样本验证结果

当前核验（10,000 条规模）：**10,000 个发行版本，15 个类别，11,229 次类别归属；99,164 条评论全部 is_demo=true**。include_demo=false 在默认 min_comments=1 下是空排行；传 min_comments=0 则仍可列出全部发行版本，但选中评论为 0。这是正确结果，不应为了制造热度而把演示评论当作真实意见。

（早期 1,500 条规模时的数字为：1,500 版本 / 13 类别 / 1,724 次归属 / 14,496 条评论。）

首要类别选样上限 500 不等于所有类别的计数上限 500：多类别记录的次要标签也参与本统计。样本不是随机/代表性市场样本。生成的演示日期不是实际听感事件。

## 实现与测试

- `vinyl_api/filters.py`：共用发行筛选，保持目录/统计的筛选含义一致。
- `vinyl_api/statistics.py`：MongoDB $match / $project / $map / $filter / $reduce / $group / $facet / $sort。先算发行级指标，再分支计算范围总量、合资格总数和页面；不嵌套 $facet，不写数据库。
- `tests/test_statistics_api.py`：36 项（25 参数/方法检查，8 自有临时库检查，3 真实种子库只读检查）。小样本人工可核算；真实数据用独立 Python Counter 与循环核算全部 1,500 个发行版本、全部排行榜页面，核对 ID、计数和日期。
- 新增/删除/级联后统计变化测试在 marker-owned UUID 临时库完成；测试工具验证主库全部集合内容指纹不变，清理只删除自己创建的临时库。
- 最新完整 pytest 223/223，无跳过；真实 HTTP 统计 13/13，CRUD 30/30、认证 16/16、查询 13/13 回归通过。临时服务器均已关闭。

```powershell
D:\Python\python.exe -m pytest -q
D:\Python\python.exe dev\smoke_statistics_api.py
```

证据：`dev/statistics_api_pytest.xml`、`dev/statistics_api_validation.json`、`dev/statistics_api_smoke_results.json`。

Postman：统计请求现已并入 `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json` 的 `4. Statistics (public)` 文件夹（13 请求）。**Test Suite 已实际执行 Runner 并导出**：77 请求 / 127 断言 / 0 失败。统计部分不需要管理员密码。本节 pytest / urllib 证据不是 Postman 证据，详见 `postman/README.md`。
