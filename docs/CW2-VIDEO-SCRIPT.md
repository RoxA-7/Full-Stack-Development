# Side A · CW2 录屏逐字稿

**英文口播｜中文画面提示｜目标 4 分 45 秒左右，最长 5 分钟**

只读「口播」部分。「画面」是鼠标、页面和代码切换提示，不用念。下面是提词底稿；代码段先自己跑一遍，用能解释清楚的说法讲。

## 录制前准备（不录）

- 录前按 `docs/CW2-REVIEW-START.md` 检查 Flask、Angular 和演示数据库。用三个独立浏览器会话：游客、普通账号、管理员。后两者提前登录；演示账号弹窗时不输入密码，也不展示令牌或浏览器存储。
- 游客从目录首页开始。在同一标签页打开一张唱片再返回，预先准备 `Recently viewed`。确认首页精选是 `Heart Of Glass`（Blondie，1979 年英国版）。Picks 每 7 秒轮播；开场前刷新并把鼠标停在精选区，暂停在第一张。普通账号准备一张尚未收藏的版本，歌单名用 `Late Night`。管理员只改自己的临时发行，准备 `Side A Demo Pressing`、`Demo Artist`、`A1`、`90` 秒，标题改为 `Side A Demo Pressing — Revised`。提前打开下面提到的代码文件。
- 把浏览器和编辑器的字调到录出来也能读。先试录对时；如果超过 4:50，先省略 `References` 的画面或评论编辑，不压缩 CRUD 和代码讲解。

## 0:00–0:23｜介绍项目

**画面：** 停在游客目录，指一下站点标题、目录列表和右栏精选，不急着滚动。

**口播：** Hi, I’m Weiqi Luo. This is Side A, a vinyl archive for people who want to compare pressings and discuss individual tracks. Each record represents a specific release edition rather than just an album title. The frontend uses Angular and Bootstrap with my existing Flask and MongoDB catalogue.

## 0:23–1:10｜游客：筛选、账号弹窗、最近浏览

**画面：** 选 `Pop`，搜 `Blondie`，切一次排序。用右栏 `My Library` 里的 `Sign in` 打开弹窗，点 `Create an account`，然后按 `Esc`。点 `Recently viewed`；如果 Picks 已换片，先用名单选回 `Heart Of Glass`，再打开英国版并展开左栏 `Track listing`。有余量才点 `References`。

**口播：** As a guest, I can filter by Pop and search for Blondie without clearing the genre. My Library stays in the same place before and after sign-in. I can switch to registration in this dialog and close it without losing my search. Recently viewed works without an account and stays in this browser tab. Here is the UK edition of Heart of Glass. The track list opens inside the left sidebar.

## 1:10–1:58｜普通账号：收藏、歌单、评论

**画面：** 切到已登录的普通账号。点目录行右端的心形；打开 `My Library → Manage → Playlists → New list`，输入 `Late Night`。打开这张唱片，在曲目表 `Playlist` 列点 `Add to list` 并确认，再打开曲目讨论，发一条简短评论。

**口播：** With a listener account, I can save this particular pressing from the catalogue. My Library shows my favorites and private playlists. In Manage, I’ll make a playlist called Late Night. On an edition, Add to list opens the playlist picker without leaving the track table. These lists are stored with my account, and the tracks link to their discussions. Here I can post a comment and edit or delete my own comments.

## 1:58–2:50｜管理员：新增、编辑、保留子记录

**画面：** 切到已登录的管理员，打开 `Add release`。空表点一次 `Create release`，随后填标题和艺人，创建发行。点 `Add track` 建一首 90 秒的 `A1`；点 `Edit release` 改标题、保存；停在新标题和仍存在的曲目。确认删除可用预备好的临时记录展示，时间紧就录后清理，不要删原始唱片。

**口播：** The administrator has a separate workflow. The form stops me submitting a release without a title and artist. After creating this temporary edition, I’ll add a track at position A one. Now I’ll edit the release title and save it. This sends a PUT request to replace the editable release metadata. The track is still here after saving, because the release edit doesn’t replace the child tracks or their comments.

## 2:50–4:22｜代码 walkthrough：三个设计决定

**画面一：** `frontend/src/app/features/catalogue/catalogue.ts`，找 `query$` 和 `switchMap`，指给老师看它如何调用 `api.list(query)`。

**口播：** The first design decision was to keep the submitted catalogue query in the URL. That makes a filtered page shareable and supports the browser’s Back button. The Angular form holds what the listener is typing. Once a query is submitted, `switchMap` unsubscribes from the previous request, so an older response cannot overwrite newer results. Paging stays on the server instead of loading the entire catalogue into the browser.

**画面二：** `frontend/src/app/features/admin/metadata-form.ts`，指 `FormArray`、`serializeMetadata`；然后在 `frontend/src/app/core/admin-api.ts` 指 HTTP `put`。

**口播：** For the release editor, typed form arrays model repeated fields like artists, labels and formats. This lets the administrator add or remove rows without flattening them into a text field. `serializeMetadata` builds the nine fields that the PUT endpoint expects. Sending the whole response object back would mix editable fields with source identifiers and child records, so the form sends an explicit payload instead.

**画面三：** `frontend/src/app/core/session.ts`，指 `sessionInterceptor`；切 `vinyl_api/library.py` 指 `owned_library()`。

**口播：** Finally, the interceptor attaches the access token only to opted-in, first-party API requests, so external providers don’t receive it. Hiding controls in Angular helps navigation, but it isn’t authorization. This server function gets the owner ID from the authenticated account, not from a form field. That is what keeps favorites and track lists private, even when someone calls the API directly.

## 4:22–4:48｜测试与收尾

**画面：** 打开 `CW2 Testing Summary`，指 Vitest 结果和 `LIB-01 / LIB-02`，再切回项目。只出示实际结果，不把自动化检查说成手工完成的。

**口播：** The testing report records forty-nine passing Vitest tests and twenty-three browser checks. The browser tests verify that signing in keeps the catalogue query and layout unchanged, and that another account cannot rename my playlist. That’s Side A. Thanks for watching.

**导出前：** 用自己的声音讲；检查 MP4 有声、文字可读、实际时长不超过 5 分钟。
