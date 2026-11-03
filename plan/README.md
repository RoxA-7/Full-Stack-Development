# CW1 Plan 当前版本：黑胶唱片

## 当前应使用的文件

- `CW1_Vinyl_Application_Plan.docx`：可编辑英文 Plan。
- `CW1_Vinyl_Application_Plan.pdf`：固定版式英文 Plan。
- `黑胶计划中文说明.md`：帮助理解方案，不代替英文 Plan。

英文 Word 与 PDF 均已实际验证为一页。排版按老师 Sample 的三个部分：Application、Dataset、Functionality，采用居中标题、分隔线和蓝色下划线分节。提交前需填写姓名、学号，由学生核对、理解并认可方案。尚未提交 Blackboard。

## 文档要求

- `COM661 CW1 Specification.pdf` 第4页：Plan 最多一页；没有明确字体、字号、行距要求。
- 文件称其 optional，但老师另行通知必须提交，所以仍按必须交处理。
- `Sample Application Plan.pdf` 的 Application、Dataset、Functionality 用作当前格式参考。
- 正式评分涉及适当的数据、复杂查询、账户认证、RESTful API、测试和文档；三层本身不保证成绩。
- `Dataset Preparation.pdf` 和 `API Development Hints.pdf` 允许自建及补充嵌套数据，但必须解释修改并展示有效功能；Yelp 示例数据禁止用于作业。

## 本次主题切换

从电影讨论切换为黑胶唱片目录与曲目讨论，层级为：

```text
Release -> tracks[] -> comments[]
```

- 源数据：Discogs 官方 2026-10-01 发行版本 XML 快照。
- 已扩容并验证：**10,000 个不同纯黑胶发行版本、49,594 条曲目、44 个国家/地区标签、15 个音乐大类、266 个细分风格**，年份 1956–2010。
- 扩容方式为**只增不改**：原 1,500 条保持字节级不变，新增 8,500 条；不 drop / 不 delete / 不 replace，不重置密码与签名密钥。
- 源数据：`../data/expanded/discogs_vinyl_1500.json`（基础）与 `../data/expanded_10000/discogs_vinyl_10000.json`（扩容后），均保留不改。
- 三层应用数据：`../data/prepared_10000/releases.json`；已导入独立数据库 `cw1_vinyl`（10,000 条）。
- 扩容验证报告：`../data/expanded_10000/discogs_vinyl_validation.json`；导入校验：`../data/prepared_10000/import_validation.json`。
- 137 个发行版本缺少年份，10 个缺少国家/地区，19,057 条曲目缺少时长，保持为空，不编造。
- 曲目位置除 A1/B2 外还有 AA1、B(d) 和小写形式，均已原样保留。
- 样本按首要大类限额选取，不代表整个黑胶市场；不是随机样本。
- 第三层听感评论不由源数据提供，已生成 **99,164 条演示评论**，全部标记 is_demo=true 和 [DEMO]。
- 已生成 11 个演示账户（1 管理员、10 普通用户），数据库只保存 bcrypt 哈希；演示日期并非真实听感事件。
- 原生 mongoexport 导出并逐字段复核通过；**pytest 236 项通过**，不能替代 Postman API 测试。

## 功能范围

三层增删改查；注册、登录、退出和角色/所有权权限；复合搜索、排序、分页；音乐大类计数与评论活跃度聚合；Flask Blueprints；输入校验；自动化 Postman 测试。

应用运行时只使用本地 MongoDB 数据，不要求连接 Discogs；此次不做网页前端。

## 完成状态

已完成：源数据、三层演示数据（10,000 / 49,594 / 99,164）、数据库导入/扩容及一页 Plan；Flask 三层查询及分页/筛选/排序；注册/登录/退出/JWT；受管理员/评论所有权保护的三层 POST/PATCH/DELETE、部分更新及级联删除。另已实现音乐类别发行数量和讨论活跃度聚合，明确说明演示评论及非市场样本。**236 项辅助测试全部通过**，统计 HTTP 13/13、CRUD 30/30、认证 16/16、查询 13/13 通过。测试只写自有临时库，主库指纹保持不改。

四个测试阶段现已合并为**一个** `COM661 Vinyl API - Test Suite` 集合，**已实际执行并导出**（4 个文件夹共 77 请求 / 127 断言 / 0 失败），运行于 **10,000 条数据规模**。

尚未完成：提交 Plan、视频录制。运行方法见 `../README.md`；写接口/统计说明见 `../dev/CRUD.md` 和 `../dev/STATISTICS.md`。

声明部分由学生本人撰写。Design and Development 文档暂不制作。

## 复用环境

后端统一使用系统 Python `D:\Python\python.exe`：Flask、PyMongo、PyJWT、bcrypt、flask-cors、pytest 及文档生成工具（python-docx、reportlab、PyMuPDF）均已装齐并实测通过。MongoDB 8.0.32 ping 成功，mongoexport 100.14.0 可用。

**注意**：`全栈开发\.dev\venv` 与 `_venv` **不可用作后端运行时**——它们的基座是 DSH 沙箱运行时，没有写权限，会导致任何文件写入失败。根因、修复与冒烟测试见 `../dev/ENVIRONMENT.md`，依赖版本锁在 `../dev/requirements.txt`。

## 历史版本

电影主题旧草稿、模仿 Sample 格式的旧模板、以及 300 条数据版本的 Plan 归档**已全部删除**，
不再保留。`plan/` 目录现在只有当前黑胶版本的文件。

## 重新生成

当前黑胶 Plan 由内容 JSON 驱动，覆盖同名 `.docx/.pdf/.txt/_preview.png` 四个文件：

```powershell
python plan/build_sample_format_plan.py --content plan/vinyl_plan_content.json
```

脚本内置断言：PDF 必须恰好一页、且必须包含 `checks` 列出的关键内容，否则直接报错。确认改动后重跑即可。
