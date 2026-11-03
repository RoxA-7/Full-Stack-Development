# 三层数据准备与导入：已完成

## 实测结果

数据库：`cw1_vinyl`，连接 `mongodb://127.0.0.1:27017`。

| 内容 | 数量 |
|---|---:|
| 黑胶发行版本 | 1,500 |
| 嵌套曲目 | 7,240 |
| 嵌套演示评论 | 14,496 |
| 演示账户 | 11（1 管理员、10 普通用户） |
| 每首曲目的演示评论 | 1–3 |
| 最大发行版本 BSON 文档 | 16,900 字节，低于 MongoDB 的 16 MiB 限制 |

所有评论的作者关联有效；用户、发行版本、曲目和评论 ID 已检查唯一。每条评论均包含 ObjectId、作者 ID、正文、BSON 日期和 Boolean 类型的 `is_demo=true`，正文以 `[DEMO]` 开头。

15 项数据准备辅助测试全部通过，演示凭据与 11 个 bcrypt 哈希逐个核验一致，未打印明文密码。

后续已实现三层查询、分页/筛选/排序、注册/登录/退出/JWT，以及受权限保护的三层 POST/PATCH/DELETE，见 `../../README.md` 和 `../../dev/CRUD.md`。全部写测试只在专属临时库执行，原始样本和 11 个演示账户保持不改；实际运行 API 后可进行授权的业务修改。音乐类别计数与评论活跃度聚合已实现，详见 `../../dev/STATISTICS.md`：当前类别归属 1,724 次，14,496 条演示评论，排除演示后为空排行。Postman Runner 执行和最终运行库导出仍未完成。

本目录的 mongoexport 是初始种子快照。实际通过 API 注册新用户/退出后，运行数据库会增加账户和撤销记录；最终需要另行全量导出，不能盲目重跑仅匹配种子基线的 export_prepared.py。

## 数据来源与真实性

- 唱片/曲目：来自 `../expanded/discogs_vinyl_1500.json`，原文件 SHA-256 已复核，保持不改。
- 评论/账户：完全是演示数据，不能冒充 Discogs 原始评论或真实听众。
- 日期：生成的演示日期，不代表真实听感事件。生成评论从 2026-10-02 12:00 UTC 起分配时间；演示账户的日期更早。
- 不补造缺失年份、国家或时长；这些原字段继续保持 null。
- ObjectId 是由实体标识生成的稳定标识，用于防止重复导入；不能用其 generation_time 推断实际创建时间，应读取显式的 created_at 字段。
- 固定随机种子 661 保证评论分布、作者关联、正文和 ID 可复现。密码首次随机生成并以 bcrypt cost 12 哈希；后续复用原 bundle，不重新生成或重置账户。

## 当前文件

| 文件 | 用途 |
|---|---|
| releases.json | 可导入的三层数据，MongoDB Extended JSON 保留 ObjectId/Date |
| users.json | 用户记录，仅含密码哈希，不含明文密码 |
| manifest.json | 来源指纹、实际数量、文件哈希及演示生成说明 |
| import_validation.first.json | 首次导入：1,500 张唱片、11 个用户新增 |
| import_validation.json | 重复导入：新增 0 条，保留原记录，实际数量一致 |
| mongoexport/releases.json | 原生 mongoexport 生成的唱片集合 JSON |
| mongoexport/users.json | 原生 mongoexport 生成的用户集合 JSON |
| mongoexport/_seed_metadata.json | 原生 mongoexport 生成的项目种子标记集合 JSON |
| mongoexport/export_validation.json | 导出数量/类型与全部字段的往返复核结果 |
| demo_credentials.local.json | **仅本地演示用的明文登录凭据，不公开、不提交到 Git** |

不要把本机凭据文件原样混进自动打包。正式提交时，另行整理给老师测试用的最小演示登录说明；该工作暂未进行。

## 操作命令

先使用已修复的系统 Python，不用旧 venv。

```powershell
# 如果 MongoDB 未运行，复用原安装启动；不重装、不删数据、不启动第二个实例。
.\dev\start_mongodb.ps1

# 默认只准备或复用文件，不写数据库。
D:\Python\python.exe data\prepare_dataset.py

# 插入缺失的种子记录并复核，数据库名固定为 cw1_vinyl。
D:\Python\python.exe data\prepare_dataset.py --import-db

# 使用实际 mongoexport 工具导出并逐字段复核。
D:\Python\python.exe data\export_prepared.py

# 数据准备辅助测试；不代替未来的 Postman 测试。
D:\Python\python.exe -m pytest tests\test_prepare_dataset.py -q
```

## 安全边界

- 没有 drop_database、删除集合、清空数据或覆盖现有唱片/用户的操作。
- 目标数据库若已有数据但缺少匹配的项目标记/来源指纹，脚本拒绝写入。
- 同一 bundle 的重复导入已经实测：新增 0 个用户、0 个发行版本。
- 对现有账户的用户名、角色或密码哈希有差异时，拒绝导入，不静默重置。
- 现有唱片记录不替换，保留已有编辑。后续 API 改动如果使基线不同，复核会报差异，不为了匹配数量撤销编辑。
- 缺失的完整种子发行版本会在重新导入时补回；这不是用于恢复/清空生产数据的 reset 命令。
- 不要删除本目录再盲目重新生成：随机凭据会变化，且不会覆盖数据库中的旧密码。
- 不写其他同学的数据库。`_seed_metadata` 仅为本项目来源标记，不是讨论层级中的第四层。

## 本次环境问题

准备文件后，原 MongoDB 进程停止，端口 27017 无监听；日志没有解释具体停机原因。使用现有 mongod 8.0.32、原数据目录和追加日志恢复了本地服务，未执行 repair、删除锁文件、重装或清空数据。启动时重定向标准流，避免命令工具等待常驻进程退出。

mongoexport 100.14.0 能连接数据库，但使用 --out 直接写项目目录时返回 Access is denied。`export_prepared.py` 使用它支持的标准输出，原样保存 UTF-8 字节，未由 Python 自行生成导出 JSON，也未修改权限。原生导出全部字段与准备数据比较一致，包括 Unicode、ObjectId、Date 和密码哈希。

后续只读 API 测试已证明 `cw1_vinyl` 三个集合的内容指纹保持不改；当前原生导出仍是同一份种子数据。

Design and Development 文档、视频和正式提交包仍按要求暂缓整理。
