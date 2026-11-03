# 认证阶段：已实现并接入三层 CRUD

> 本文的 121 项结果是认证阶段记录。后续已实现受权限保护的写接口及聚合统计，当前完整 223 项测试通过，见 CRUD.md 和 STATISTICS.md。

## 5 个新增端点

前缀 `/api/v1/auth`：

| 方法/路径 | 身份 | 作用 |
|---|---|---|
| POST /register | 无需登录 | 创建普通用户，201；重复用户名 409 |
| POST /login | 无需登录 | 验证密码，返回有效期 1 小时的 Bearer JWT |
| GET /me | 有效 JWT | 返回当前用户的公开资料，不返回密码哈希 |
| GET /admin-status | 管理员 JWT | 权限验证资源；普通用户 403，不是元数据写接口 |
| POST /logout | 有效 JWT | 撤销当前令牌；之后重放该令牌返回 401 |

注册和登录仅接受 JSON 中的 username/password；不能传 role、id、is_demo 等字段。注册永远写入 role=user、is_demo=false。角色不会从客户端或 JWT 中取，保护接口每次读取数据库中的实际角色；删除账户后，旧 JWT 也不可使用。

## 如何调用

在项目目录启动 `D:\Python\python.exe app.py`。请求 URL 示例：`http://127.0.0.1:5001/api/v1/auth/login`。

注册/登录请求头：`Content-Type: application/json`。Body 示例（请替换，不是已有演示密码）：

```json
{"username": "your_test_user", "password": "replace-with-your-own-password"}
```

- 用户名规范化为去掉外围空格的小写；最终为 3–32 位 ASCII 字母/数字/下划线，首位是字母。
- 新密码至少 8 个字符，最多 **72 个 UTF-8 字节**；bcrypt 5 不接受超长输入。不能全为空格或包含 NUL。
- 密码不会 trim：例如两端空格是密码的一部分。数据库存 cost 12 bcrypt 哈希，而不是明文。
- 登录错误统一返回 401 INVALID_CREDENTIALS，不区分未知用户名与错误密码。
- 请求最大 4096 字节，重复 JSON 键、不合法类型、额外字段、非标准 JSON 常量均被拒绝。

登录响应 `data.access_token` 是凭据。后续请求头：

```text
Authorization: Bearer <这里填刚得到的 access_token>
```

Postman 可在 Authorization → Bearer Token 设置。JWT 不放 URL，不使用 Cookie；不要在公开截图中显示完整密码或有效 token。

/me、/admin-status 不需要 Body；/logout 使用 POST，**Body 选 none**。退出只撤销这一个登录令牌：另一设备/另一登录发出的 token 仍有效。不等于退出所有设备；过期后需要重新登录，目前没有 refresh token 或密码重置接口。

现有账户 demo_admin、demo_user01–10 的随机密码仅在 `data/prepared/demo_credentials.local.json` 本机文件中；未修改它们，也未把它们复制到测试或报告。

## JWT、密钥和撤销

- 只接受 HS256，验证签名、issuer、audience、sub/jti/iat/nbf/exp 及日期类型；拒绝过期、未来生效、无签名或错误算法的 token。
- JWT 是签名，不是加密。payload 只放 ID、随机 jti、有效期等，不放密码，也不信任 role claim。
- 优先使用操作系统环境变量 JWT_SECRET（32–512 UTF-8 字节）。不设置时，首次认证会在 `.secrets/jwt_secret.local` 生成并复用本机随机开发密钥，避免每次重启都换密钥。
- `.secrets/` 已忽略 Git，**不得放入提交 ZIP 或公开分享**。不要删除、编辑或公开密钥；密钥改变后原 token 签名不再有效。`.env` 文件没有自动加载功能。
- 退出在本项目数据库的 `_auth_revocations` 写入 jti/用户 ID/日期，不保存完整 JWT。expires_at 是 BSON Date，TTL 索引会在过期后清理；即时拒绝通过查撤销记录和验证 JWT exp 实现，不等待 TTL 后台清理。
- 所有认证响应设置 Cache-Control: no-store，401 带 WWW-Authenticate: Bearer。

这些是本地课程 API 的认证基础，不是生产部署审计。对外部署前仍需 HTTPS、登录限流、密钥管理和运维监控等。当前没有登录限流，不能声称已防护暴力破解。

## 权限基础与范围

`vinyl_api/security.py` 提供 require_auth、require_role("admin")、require_comment_owner：本人可管理自己的评论，管理员可管理全部评论，其他用户 403。

这些策略现在已接入真实三层 POST/PATCH/DELETE，保留父子关系验证。管理员维护发行版本/曲目；用户管理本人评论，管理员可审核全部评论；PUT 不提供。详见 CRUD.md。认证阶段的策略探测路由仅存在于测试应用。

## 测试与数据保护

```powershell
D:\Python\python.exe -m pytest -q
D:\Python\python.exe dev\smoke_auth_api.py
```

- 认证阶段 121/121 辅助测试通过：原有 62 项＋认证 59 项；认证真实 MongoDB 集成 12 项，无跳过。CRUD 阶段 187 项通过，统计阶段完整 223 项通过；原有认证测试同步回归。
- 认证真实 HTTP 冒烟 16/16，通过后回归公开查询 13/13。
- 认证写入只在随机 UUID 名称的全新临时数据库完成。清理必须验证本次专属标记；不会清空已有库。
- 主库 cw1_vinyl 的全部集合内容指纹前后相同；临时库及临时 HTTP 服务器已清理。
- 覆盖非法 JSON/输入、72 字节密码边界、管理员注册注入、JWT 篡改/算法/过期、角色实时更新、退出重放、应用重启、其他 token 不受影响、评论本人/他人/管理员政策、删除及损坏账户的拒绝行为。
- 报告：`dev/auth_api_validation.json`、`dev/auth_api_pytest.xml`、`dev/auth_api_smoke_results.json`；不记录实际密码、token 或签名密钥。

Postman：认证请求现已并入 `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json` 的 `2. Authentication` 文件夹（16 请求）。**Test Suite 已实际执行 Runner 并导出**：77 请求 / 127 断言 / 0 失败。pytest/HTTP 冒烟不能代替要求的 Postman 自动化结果。

实际启动 API 后手工注册、退出会正常写主库的账户/撤销集合，这是业务行为，不是种子重置。运行库已用原生 mongoexport 导出（10,000 条），提交包中的数据 zip 即该导出，不是初始种子快照。
