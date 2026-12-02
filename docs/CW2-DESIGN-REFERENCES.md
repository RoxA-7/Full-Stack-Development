# Side A — Awwwards 设计参考

查看了 Awwwards 项目页、展示图，以及三个项目的实际站点。以下是 Side A 下一版的设计建议，不复用参考项目的照片、字体文件、代码或版式。

| 参考 | 观察到的设计 | Side A 可以怎么用 |
| --- | --- | --- |
| [B/D® JAMS](https://www.awwwards.com/sites/b-d-r-jams) · [站点](https://jams.basicagency.com/) | 首屏的 Crate / Grid 切换对应两种浏览方式；叠放的是具体的选集，每张都能进入内容，不是静态唱片装饰。 | 以「翻唱片」为试听般的探索动作：从现有 API 显示少量可点击的真实发行版本，印上艺人、年份和流派。保留高效的结果列表，不把整个目录做成叠卡，也不暗示应用支持音乐播放。 |
| [Neutra VDL Studio & Residences](https://www.awwwards.com/sites/neutra-vdl) · [站点](https://neutra-vdl.org/) | 标题、导语、索引和图片共用一条对齐体系；大留白把它们分开，细线串起并列的模块。 | 用这个方向做目录骨架：导航、搜索、结果计数、排序、行项目对齐。专辑名、艺人、年代的层级要稳定，不靠色块分组。 |
| [RCA Records](https://www.awwwards.com/sites/rca-records) · [站点](https://www.rcarecords.com/) | 品牌视觉很大胆，但集中在开场及艺人内容，不需要每一个控件都有特殊样式。 | Side A 只有一处强识别区，让文字和排版形成品牌；管理表单和评论保持熟悉、实用。不要引入自动播放、滚动劫持或大型动画。 |

## 建议方案：首屏可逛，下面好查

- **首屏左侧**：短标题与艺人／唱片名搜索；右侧为少量可进入详情的真实版本索引，不再用单幅装饰图撑版。没有封面资源时，做真正有元数据的排印索引卡，不伪造封面。
- **首屏以下**：结果计数、排序和流派入口对齐；结果默认是易扫读的列表，次级筛选按需展开。手机先露出搜索和结果，探索区退居次位。
- **详情页**：让版本、艺人和年份先被看见；曲目、讨论和相似版本各有明确入口。只给悬停、焦点或切换使用轻量动效，并尊重 `prefers-reduced-motion`。

## GradientDeck UI：本次实现

阅读下列项目的 `design.md`，只吸收布局和层级，不采用其商业字体或素材。维持用户指定的黑、朱红和奶油白。

| 参考 | 落到 Side A 的规则 |
| --- | --- |
| [FRAMA](https://ui.gradientdeck.com/styles/frama) | 用方角、细边框和分隔线做搜索、按钮及目录，不靠浮层阴影区分结构。 |
| [MUBI Notebook](https://ui.gradientdeck.com/styles/mubi-notebook) | 用小编号、主标题、元数据形成印刷目录的层级，结果区对齐计数和行标题。 |
| [The Surfer’s Journal Archives](https://ui.gradientdeck.com/styles/the-surfers-journal-archives) | 一个画面只突出一条真实发行记录，翻页控件放在下缘，保留通向完整档案的入口。 |

Angular 负责状态、真实 API 数据和路由；Bootstrap 提供 `input-group`、`btn-group`、表单和表格样式。手机默认折叠专题区，搜索、筛选、CRUD 和权限保持不变。

## 方案 A：桌面三栏

参考 [Spotify 桌面端的侧栏分工](https://newsroom.spotify.com/2023-06-20/spotify-desktop-experience-redesign-your-library-now-playing-views-customize/)，但不采用其配色、播放器或素材。Side A 的左栏是筛选，中栏是目录，右栏是精选唱片；固定顶栏承载全站搜索。平板把可折叠的精选区放到结果之后，手机再折叠筛选，仍使用黑、朱红和奶油白。
