# 抖音评论与回复分页

`POST /douyin/comment` 的 `pages` 只限制顶层评论页数。开启 `reply=true` 后，每条顶层评论的回复使用独立的 `reply_pages` 上限，默认 1 页。`count` 是每页顶层评论请求数量，`count_reply` 是每页回复请求数量。

例如，下面的请求最多获取 2 页顶层评论；每条有回复的评论最多请求 3 页回复。回复请求不会增加或扣减顶层评论的页数，也不会影响其他评论的回复页数。

```json
{
  "detail_id": "视频ID",
  "pages": 2,
  "count": 20,
  "reply": true,
  "reply_pages": 3,
  "count_reply": 20
}
```

自动采集回复时，总请求数取决于获取到的顶层评论数量和每条评论的回复页数。`pages` 不是顶层评论和所有回复的请求次数总和。

需要分别记录进度时，建议先设置 `reply=false` 获取顶层评论，再对 `reply_comment_total > 0` 的评论调用 `POST /douyin/reply`，传入 `detail_id`、`comment_id`、`pages` 和 `count`。该接口的 `pages` 独立限制这条评论的回复页数。

平台提前返回无更多数据时会停止请求，因此实际结果可能少于配置上限。

首次启动生成 `Volume/settings.json` 时，也会应用 `.env` 或环境变量中配置的 `DOUYIN_COOKIE`、`TIKTOK_COOKIE`，无需通过重启加载首次配置的 Cookie。

2026-12-05 已使用真实 Cookie 验证完整搜索、评论、回复和 CSV 导出流程。新版请求签名和 SDK 环境字段也已同步修复。实测数量、文件位置及问题定位见 [真实接口测试结果](LIVE_TEST_RESULT.md)。
