# 数据导出说明（mongoexport）

本目录是 CW1 提交要求的数据包内容：**每个 MongoDB 集合一个 JSON 文件**，全部由 `mongoexport` 生成。

## 源数据库

| 项目 | 值 |
|---|---|
| 数据库 | `cw1_vinyl` |
| MongoDB 版本 | 8.0.32（本地 `127.0.0.1:27017`） |
| 导出工具 | MongoDB Database Tools **100.14.0** 的 `mongoexport` |
| 导出格式 | `--jsonArray --pretty`（Extended JSON，保留 `$oid` / `$date`） |

## 文件与记录数

| 文件 | 集合 | 记录数 | 说明 |
|---|---|---:|---|
| `releases.json` | `releases` | **10,000** | 顶层文档；内嵌 `tracks[]`（49,594 条），每个 track 再内嵌 `comments[]`（99,164 条，全部 `is_demo=true`） |
| `users.json` | `users` | **23** | 11 个种子演示账户 + 12 个 Postman 测试运行创建的账户；含 bcrypt 密码哈希（**不是明文密码**） |
| `_seed_metadata.json` | `_seed_metadata` | **2** | 原始种子标记 + 扩容标记（namespace、seed、源文件 SHA-256、追加条数） |

导出后已重新解析校验：三层嵌套完整（首条 `Stockholm` 含 6 曲目、11 评论），编号唯一。

## 关于 `users.json` 里的 `password_hash`

该字段是 **bcrypt 哈希**（`$2b$12$...`），不是明文密码：

- 无法从哈希反推原始密码，符合认证系统的正常做法；
- 作业要求导出**每个集合**，而认证实现本身正是评分项（Use of individual user accounts and appropriate authentication），因此必须包含；
- 这里的账户是**本地演示账户**，不是真实个人账户，密码仅用于本作业演示；
- 明文密码仅保存在本机的 `data/prepared/demo_credentials.local.json`，**已加入 `.gitignore`，不在本数据包内**。

## 三层数据结构

```text
releases (10,000 条)
└── tracks[]  (49,594 条曲目)
    └── comments[]  (99,164 条评论，全部 is_demo=true)
```

评论不是 Discogs 源数据，而是本项目生成的**演示评论**，每一条都带 `"is_demo": true` 明确标记，**零条未标注**，不会冒充真实用户评价。

## 数据规模沿革

| 阶段 | 发行版本 | 曲目 | 演示评论 |
|---|---:|---:|---:|
| 初始验证样本 | 300 | 1,380 | 0 |
| 首次扩容（多类型） | 1,500 | 7,240 | 14,496 |
| **当前（只增不改追加）** | **10,000** | **49,594** | **99,164** |

扩容是**追加式**的：原 1,500 条记录保持字节级不变，新增 8,500 条经核验未出现过的官方记录；脚本不做 drop / delete / replace，也不重置密码哈希或签名密钥。

## 复现命令

```powershell
# 注意：若 mongoexport.exe 位于带 Low 完整性标签的目录下，需先复制到普通可写目录，
# 否则任何目标路径都会返回 "Access is denied"。
mongoexport --db=cw1_vinyl --collection=releases --out=releases.json --jsonArray --pretty
mongoexport --db=cw1_vinyl --collection=users    --out=users.json    --jsonArray --pretty
mongoexport --db=cw1_vinyl --collection=_seed_metadata --out=_seed_metadata.json --jsonArray --pretty
```
