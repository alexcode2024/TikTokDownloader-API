# 修复与真实接口测试结果

测试日期：2026-12-05。使用项目 `.env` 中用户配置的 Cookie 和 Chrome `158.0.0.0` User-Agent，调用真实抖音接口。Cookie 来自局域网另一台 Windows 电脑，在本机测试可用。未修改 `.env`，未将 Cookie 或会话令牌写入测试报告。

## 最终结果

**已验证“关键词搜索 → 视频 ID → 顶层评论 → 自动回复 → CSV 导出”的完整流程。** 最终测试直接通过项目的 FastAPI 路由和 HTTPX 客户端完成，无需运行浏览器。

| 功能 | 结果 | 本轮真实数据 |
| --- | --- | --- |
| 综合搜索“新能源汽车” | 通过 | 原始接口返回 5 项，项目提取并导出其中 4 条作品记录 |
| 视频搜索“新能源汽车” | 通过 | 返回并导出 5 条视频记录 |
| 搜索结果视频的评论和回复 | 通过 | 视频 `7714211776660835619`：10 条顶层评论、22 条回复，共 32 条记录，已导出 CSV |
| 另一公开视频的评论和回复 | 通过 | 视频 `7713382066792456873`：10 条顶层评论、4 条回复，本轮共 14 条记录 |
| 首次读取环境 Cookie | 通过 | 首次创建配置时直接应用 `.env` 或环境变量，无需重启 |

两次评论测试均使用 `pages=2, count=5, reply=true, reply_pages=2, count_reply=3`。实际请求全部返回 HTTP 200、`status_code=0` 的非空 JSON，未出现 `verify_check` 或零字节响应。

## 已修复的问题

### 评论与回复分页

- 顶层评论 `pages` 与每条评论的回复 `reply_pages` 独立计数。
- `reply_pages` 默认 1 页，只有 `reply=true` 时生效。
- 回复的剩余页数不再覆盖顶层评论页数，第一条回复线程结束后会继续处理其他线程。
- 内部显式指定 `pages=0` 时，不再回退到全局 `max_pages`。
- 顶层评论请求失败或返回空页时，不再重复采集上一页的回复。

搜索结果视频的实测中，5 条评论包含回复：前 3 条各请求 2 页回复，游标均为 `0 → 3`；后 2 条各返回 2 条回复并声明无更多数据，因此各请求 1 页。顶层评论仍继续请求第 2 页，使用平台返回的游标 `10`。这验证了回复不会消耗顶层页数，回复线程也不会共享页数预算。

参数说明见 [评论与回复分页](COMMENT_PAGINATION.md)。

### 搜索和回复签名

原版 `a_bogus` 算法过旧，导致搜索返回 `search_nil_info.search_nil_type=verify_check`，回复接口返回 HTTP 200 但响应体为空。

排查时，同一份 Cookie 在本机真实浏览器中可以搜索和加载回复；将浏览器签名的原始 URL 交给 HTTPX 也能成功，而换成旧签名就失败。因此此前建议“先在浏览器完成验证再更新 Cookie”不适用于此次问题。

已适配新版 bdms.js `v1.0.1.19-fix.01` 签名，并依据成功浏览器请求修正 SDK 环境字段，保证 User-Agent 摘要与载荷字段一致。只更换上游新版算法仍不足以通过回复接口，环境字段也需要同步。User-Agent、请求头和版本参数已使用用户提供的 Chrome 158 配置。

保留 `ABogus()`、平台参数和字典查询参数的兼容接口；POST 表单按 HTTPX 实际发送的内容签名。来源、固定上游版本和本地适配记录见 [第三方声明](../THIRD_PARTY_NOTICES.md)。此次未逐一实测收藏、账号或 TikTok 等其他接口。

### 首次配置 Cookie

首次生成 `Volume/settings.json` 后立即应用环境 Cookie，并避免把运行时 Cookie 写入默认配置对象。

## 本地验证

```bash
.venv/bin/python -m pytest src/testers -q
.venv/bin/python -m compileall -q main.py src
.venv/bin/ruff check src/encrypt/aBogus.py src/interface/template.py src/testers/test_signing.py
.venv/bin/ruff format --check src/encrypt/aBogus.py src/interface/template.py src/testers/test_signing.py
git diff --check -- src docs THIRD_PARTY_NOTICES.md licenses
```

29 项测试通过，覆盖独立分页、回复线程提前结束、空页/失败请求、零页数、关闭回复、API 参数传递、首次 Cookie 加载，以及固定时间和随机源下的签名参考向量、User-Agent 绑定、SM3 标准向量、请求体与签名内容一致性。签名参考向量使用固定上游实现及本次验证通过的 SDK 环境字段生成。

## 输出文件

- 完整流程请求和数量记录：`Volume/live_test/integrated_20261205.json`
- 搜索结果视频的 32 条评论及回复：`Volume/Data/Works7714211776660835619_CommentData.csv`
- 视频搜索结果：`Volume/Data/Search_Data_2026_12_05_14_00_06_VideoSearch_新能源汽车_GeneralSort_Unlimited_Unlimited_Unlimited.csv`
- 综合搜索结果：`Volume/Data/Search_Data_2026_12_05_14_00_04_GeneralSearch_新能源汽车_GeneralSort_Unlimited_Unlimited_Unlimited_Unlimited.csv`
- 另一公开视频的评论文件：`Volume/Data/Works7713382066792456873_CommentData.csv`；该文件累计包含前轮测试数据，本轮新增 14 条

对本次 CSV 和诊断 JSON 检查，未发现所用 Cookie 中的 sessionid、sessionid_ss、sid_tt、passport_csrf_token、UIFID、msToken 或 ttwid 原值。诊断文件不保存完整请求 URL 或请求头。

测试仅临时启用 CSV 导出，未修改正式 `storage_format`。正式启动如需持续导出，将 `Volume/settings.json` 中的 `storage_format` 设置为 `"csv"`，然后执行 `.venv/bin/python main.py api`。测试没有留下运行中的 API 服务。

本次结果确认当前 Cookie 和当前接口可用；平台返回的数据量、结果排序和后续 Cookie 有效期仍由抖音决定。
