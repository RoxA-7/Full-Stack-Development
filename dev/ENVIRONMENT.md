# 开发环境（已修复并实测）

> 本文替代 2026-10-10 21:14 版本的 `ENVIRONMENT.md`。旧版结论「后端运行时继续使用 `.dev\venv`」**是错的**，原因见第 2 节；该 venv 不能作为后端运行时。

## 1. 结论：用哪个解释器

**后端、测试、脚本统一使用系统 Python：**

```
D:\Python\python.exe          Python 3.12.2   可写、可用
```

依赖版本已锁定在 `dev/requirements.txt`。全部已实测导入（`dev/check_environment.py` 9/9 通过）：

| 包 | 版本 | 用途 |
|---|---|---|
| Flask | 3.1.3 | Web 框架 |
| flask-cors | 6.0.5 | CORS（课程约定） |
| pymongo | 4.18.3 | MongoDB 驱动 |
| PyJWT | 2.10.1 | JWT 令牌 |
| bcrypt | 5.0.0 | 密码哈希 |
| pytest | 8.4.2 | 辅助测试（**不能代替**作业要求的 Postman 自动化测试） |
| dnspython | 2.8.0 | pymongo 依赖 |

同一解释器还带有文档生成工具：`python-docx` 0.8.11、`reportlab` 4.4.4、`PyMuPDF` 1.27.2.3、`pillow` 11.3.0。因此代码、数据、PDF 全流程可用同一个解释器，无需切换。

**不要用** `.dev\venv\Scripts\python.exe` 或 `_venv\Scripts\python.exe` 跑后端。

## 2. 原故障与根因（已查明）

**症状**：`.dev\venv` 的解释器写不了任何文件——工作区写文件失败、`mkdir` 失败、`tempfile` 连临时目录都取不到。

**根因**：该 venv 是用 **DSH 沙箱运行时自带的解释器**创建的。看它的 `pyvenv.cfg`：

```
home = C:\Users\29919\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python
```

而该运行时目录的 ACL 只给沙箱账户读+执行权限，没有写权限：

```
C:\Users\29919\.dsh\dsh-runtimes\dsh-primary-runtime
    RoxA\CodexSandboxUsers:(I)(OI)(CI)(RX)     ← 仅 RX
```

venv 的 `home` 指向一个不可写的基座后，进程既不能写 `__pycache__`，也拿不到可用的临时目录，于是 `PermissionError`。

**排除项**：不是 Windows Defender 的受控文件夹访问（状态为关闭）；不是工作区 ACL 损坏（工作区 ACL 正常）；不是 `.dev` 的 Low 完整性标签单独造成的——**换成可写的基座解释器即可全部恢复**。

**修复**：不用重建 venv，直接使用系统 Python（可写），并补装缺失的两个包：

```powershell
python -m pip install pymongo==4.18.3 bcrypt==5.0.0 flask-cors==6.0.5
```

若需完全复现环境：

```powershell
python -m pip install -r dev\requirements.txt
```

## 3. 冒烟测试（每次改动环境后跑一次）

```powershell
python dev\check_environment.py
```

覆盖 9 项：解释器、工作区写文件、建目录、`tempfile`、从工作区导入模块、**MongoDB 增查删往返**、bcrypt 哈希校验、JWT 编解码与签名拒绝、Flask + Blueprint 路由。测试只在 `_envcheck/` 临时目录内写文件（结束时自动删除），并会自建自删 `cw1_vinyl_envcheck` 数据库，**不触碰任何现有数据**。退出码 0 表示全部通过。

## 4. MongoDB

- 连接：`mongodb://127.0.0.1:27017`
- 版本：**8.0.32**，进程已在运行（`mongod.exe`，监听 `127.0.0.1:27017`）
- 数据目录：`D:\Desktop\我的文件\课程资料\全栈开发\.dev\mongodata`
- 当前库：`cinescope_db`、`trailmate_db`（**同目录其他同学的项目，不得修改或覆盖**）

**本项目必须使用独立数据库名**，建议 `vinyl_db`（或 `cw1_vinyl`），导入前先确认不会与上述两个库冲突。

## 5. mongoexport（作业强制要求）

```powershell
D:\Desktop\我的文件\课程资料\全栈开发\.dev\tools\mongodb-database-tools-windows-x86_64-100.14.0\bin\mongoexport.exe
```

实测 `--version` 返回 **100.14.0**；不在 PATH，需用完整路径。正式提交要求「每个集合由 mongoexport 生成的 JSON 文件」，因此导出步骤必须用这个工具，不能只靠 Python 写 JSON。

## 6. 其它工具

| 工具 | 状态 |
|---|---|
| git | 2.54.0 ✅（可做版本管理与代码清单） |
| node / npm | 已安装 ✅（如需 Newman 跑 Postman 集合） |
| pdftotext | `C:\texlive\2025\bin\windows\pdftotext.exe` ✅ |
| LibreOffice / soffice | ❌ 未安装 —— PDF 走 PyMuPDF/reportlab 或浏览器无头打印 |

## 7. 注意事项

- 系统 Python 的 `PyJWT` 是 2.10.1，与 `.dev\venv` 的 2.15.1 不同；两者 API 在本作业用到的范围内一致，`requirements.txt` 已锁定 2.10.1。
- 未修改任何全局 PATH、未重建 venv、未改动 MongoDB 数据、未修改 ACL 或系统安全策略。
- 若日后换机器或换路径，先跑 `dev\check_environment.py` 确认，再开始写代码。

## 8. 后续数据准备阶段记录

上述环境修复完成后，数据准备阶段曾发现原 mongod 停止、27017 无监听。日志未显示确切停机原因。已用现有 8.0.32 二进制及原数据目录恢复，追加原日志，未 repair、删除锁文件、安装服务或清理数据；启动助手为 `dev/start_mongodb.ps1`，标准流重定向到 `dev/logs/`，避免常驻进程阻塞命令工具。

本阶段只新增了本项目独立 `cw1_vinyl` 数据库。该库随后扩容至 **10,000 个发行版本、49,594 条嵌套曲目、99,164 条嵌套演示评论**，用户集合含 11 个种子演示账户及测试运行产生的账户（共 23）。其他项目数据库未被清空或写入。本段是后续状态记录，不改变上文对环境修复操作范围的描述。

mongoexport 100.14.0 的 --out 直接写当前项目返回 Access is denied；采用工具支持的标准输出，并由系统 Python 原样保存 UTF-8 字节。`data/export_prepared.py` 已逐字段验证原生导出与准备数据一致，没有用 Python 自行生成导出 JSON，也未修改权限或安全策略。

当前后端程序仍未开发。Data preparation 测试已 15/15 通过，不能替代后续 Postman 自动化 API 测试。
