# Side A — 录制和提交前检查

## 录制前

- 按 `CW2-REVIEW-START.md` 启动独立演示数据库、Flask 和 Angular。准备游客、普通账号、管理员三个独立会话；后两者提前登录。不展示密码、令牌、环境变量或浏览器存储。
- Picks 默认每 7 秒轮播。刷新后把鼠标停在精选区，可暂停在第一张 `Heart Of Glass`；录到详情前也可从名单选回它。
- 亲手试一遍：只用 Tab / Enter 进入目录并翻页；窗口缩到手机宽度，确认曲目表能横向滚动；用滚轮或键盘试滚 My Library 列表（滚动条已隐藏）；切换到另一普通账号，确认看得到评论但看不到别人的编辑/删除按钮。脚本已有对应验证，自己操作过再写为人工检查。

## 建议录制路线（4:50 以内，自己出声讲解）

| 时间 | 画面 / 讲什么 |
| --- | --- |
| 0:00–0:23 | 介绍 Side A；目录每条记录是一个发行版本，不是一个唯一专辑。 |
| 0:23–1:10 | 游客组合筛选、排序；`My Library` 打开登录弹窗并切到注册，不输入密码；关闭后查看 `Recently viewed`，打开英国版 `Heart Of Glass`，展开曲目。 |
| 1:10–1:58 | 已登录普通账号从目录行收藏，在 `My Library → Manage → Playlists` 新建歌单；从曲目表加入歌单，再发一条评论。 |
| 1:58–2:50 | 管理员新增临时发行版本和曲目；用 PUT 保存完整发行元数据，展示曲目仍在。演示只操作临时记录。 |
| 2:50–4:22 | 讲三个代码点：目录 `query$ → switchMap → HttpClient`，编辑表单 `FormArray → serializeMetadata → PUT`，以及 Bearer 拦截器和 API 端权限。 |
| 4:22–4:48 | 用测试报告收尾：49 项 Vitest、23 项浏览器检查。 |

最后检查 MP4 有声音、可播放、不超过 5 分钟。代码说明用自己的理解讲，不必照念。不要为了演示去改删原始 Discogs 记录。

## 准备上传

准备好的候选材料在 `submission/CW2/`：前端 ZIP、代码清单 PDF、API 端点 PDF、测试 PDF（含脚本）、Compodoc 指引 PDF。`evidence/` 是本地留档，不是提交项。官方自评表的副本标为 `TO_COMPLETE.xlsx`，分数与评语留给本人填写。

可用于自评的核验点：Use of Angular（typed reactive forms、`FormArray`、signals）；Application Structure（lazy routes、单一职责服务、URL 状态）；Communication（实际 GET/POST/PUT/PATCH/DELETE 及授权）；Usability（权限反馈、焦点、手机布局、生成数据标注）；Submission（测试报告、文档和 MP4）。评分和反思以你实际验证、能讲清楚的内容为准。

最后补齐 **有声 MP4、本人自评 XLSX**。AI 使用材料按之前约定由本人完成。复查 Blackboard 的最新版要求和提交入口；不要上传候选目录里的空白表或本地日志。
