# 抖音 Web API 对接说明

适用仓库：<https://github.com/alexcode2024/TikTokDownloader-API>

原接口代码基线：`115f6a0`；2026-12-05 增加 `POST /douyin/hot` 并同步核对。本文描述当前代码的实际行为，适合交给其他项目的开发者对接。后续升级应重新核对请求模型和返回字段。

配套文件：[OpenAPI 3.1 接口定义](openapi.douyin.json)，可导入支持 OpenAPI 的 Apifox、Postman 或接口开发工具。该文件依据当前 FastAPI 路由和 Pydantic 模型生成，补充了鉴权、响应示例和整理后数据的字段说明；线上原生定义仍以服务的 `/openapi.json` 为准。

文中响应示例使用合成内容和示例地址，展示结构，不代表可下载的真实媒体。`message`、作品类型等文本会受服务端语言配置影响，不应用这些文本作为业务状态码。

## 目录

1. [服务地址与调用约定](#1-服务地址与调用约定)
2. [认证与鉴权](#2-认证与鉴权)
3. [接口清单](#3-接口清单)
4. [通用请求参数](#4-通用请求参数)
5. [统一响应与错误处理](#5-统一响应与错误处理)
6. [分享链接解析](#6-分享链接解析)
7. [单个作品详情](#7-单个作品详情)
8. [账号作品与喜欢列表](#8-账号作品与喜欢列表)
9. [合集作品](#9-合集作品)
10. [直播间数据](#10-直播间数据)
11. [评论与自动回复](#11-评论与自动回复)
12. [单条评论的回复](#12-单条评论的回复)
13. [搜索接口](#13-搜索接口)
14. [整理后数据字段](#14-整理后数据字段)
15. [分页、导出与调用边界](#15-分页导出与调用边界)
16. [完整对接示例](#16-完整对接示例)
17. [配置管理接口](#17-配置管理接口)
18. [已验证范围与代码依据](#18-已验证范围与代码依据)
19. [热榜接口](#19-热榜接口)

## 1. 服务地址与调用约定

| 项目 | 说明 |
| --- | --- |
| 默认监听 | `0.0.0.0:5555`，监听地址不等于客户端访问地址 |
| 本机 Base URL | `http://127.0.0.1:5555` |
| 局域网 Base URL | `http://<服务端局域网IP>:5555`，替换为实际 IP |
| URL 前缀 | 业务路径直接以 `/douyin/` 开头，没有 `/api` 或 `/v1` 前缀 |
| 业务请求方法 | 全部为 `POST` |
| 请求体 | JSON，`Content-Type: application/json` |
| 响应 | 通常为 JSON；未处理异常等情况可能不是 JSON |
| 字符编码 | UTF-8 |
| Swagger UI | `GET /docs` |
| ReDoc | `GET /redoc` |
| 原生 OpenAPI | `GET /openapi.json` |

在服务端项目目录启动：

```bash
.venv/bin/python main.py api
```

启动过程可能需要首次初始化或接受项目免责声明。监听地址和端口由 `src/custom/static.py` 的 `SERVER_HOST`、`SERVER_PORT` 控制。

客户端传入标识符时使用 JSON 字符串，例如 `"7714211776660835619"`。抖音 ID 可能超过 JavaScript 安全整数范围，不要转成浮点数；对收到的 ID 可以使用 `String(value)` 或 `str(value)` 统一处理。

当前没有配置 CORS 中间件。其他站点的浏览器前端若直接跨域请求，可能被浏览器拦截；可由另一项目的后端调用，或由部署方配置同源代理/CORS。HTTPS 需要由部署环境提供，例如反向代理。

## 2. 认证与鉴权

### 2.1 客户端如何传令牌

业务接口、`GET /token`、`GET /settings`、`POST /settings` 都经过同一套令牌校验。

```http
POST /douyin/search/video HTTP/1.1
Host: your-server:5555
Content-Type: application/json
token: YOUR_API_TOKEN
```

使用名为 **`token` 的 HTTP 请求头**。没有登录、令牌签发、刷新令牌接口，也没有按用户、角色或接口划分的权限。

令牌不是抖音 Cookie。API Token 控制谁能调用本项目，抖音 Cookie 用于本项目访问抖音。

### 2.2 服务端配置与当前行为

校验逻辑位于 `src/custom/function.py`：

| 情况 | 行为 |
| --- | --- |
| `API_TOKEN` 环境变量非空 | 该值可作为有效令牌 |
| `API_TOKEN` 为空，`DOUK_API_TOKEN` 非空 | 使用 `DOUK_API_TOKEN` 的值作为环境令牌 |
| 请求令牌命中 `VALID_TOKENS` 列表 | 同样允许访问 |
| 没有环境令牌，且 `VALID_TOKENS` 为空 | 省略或传空 `token` 可以访问；传入任意非空错误令牌仍会被拒绝 |
| 已配置任一有效令牌，但请求未提供或提供错误令牌 | HTTP 403 |

**本代码基线的 `VALID_TOKENS` 包含示例令牌，因此当前不是默认免鉴权。** 部署方应配置自己的令牌，并清理或替换代码中的示例令牌，再把实际令牌通过私密方式提供给调用方。设置环境令牌不会自动禁用 `VALID_TOKENS`，两者是同时有效的允许列表。

`Settings` 初始化会加载项目根目录 `.env`；进程中已有的环境变量优先。不要把 `.env` 或真实令牌放进对接文档或版本库。

### 2.3 验证令牌

```bash
curl 'http://127.0.0.1:5555/token' \
  -H 'token: YOUR_API_TOKEN'
```

有效令牌的响应为 HTTP 200：

```json
{
  "message": "验证成功！",
  "data": null,
  "params": null,
  "time": "2026-12-05 12:00:00"
}
```

无效令牌为 HTTP 403：

```json
{
  "detail": "验证失败！"
}
```

`/token` 只验证本项目令牌，不验证抖音登录态、Cookie 有效性或采集权限。`/docs`、`/redoc`、`/openapi.json` 使用 FastAPI 默认公开文档路由，没有接入上述鉴权依赖。

## 3. 接口清单

| 方法 | URL | 功能 | 成功时 `data` 的常见形状 |
| --- | --- | --- | --- |
| POST | `/douyin/share` | 分享文本/短链接解析 | 使用单独的 `url` 字段，见第 6 节 |
| POST | `/douyin/detail` | 单个视频、图集等作品详情 | 单个作品对象 |
| POST | `/douyin/account` | 账号发布作品或喜欢列表 | 作品对象数组 |
| POST | `/douyin/mix` | 合集内作品 | 作品对象数组 |
| POST | `/douyin/live` | 直播间及流地址 | 单个直播对象 |
| POST | `/douyin/comment` | 顶层评论及可选的自动回复 | 评论/回复对象的扁平数组 |
| POST | `/douyin/reply` | 某条评论的回复 | 回复对象数组 |
| POST | `/douyin/search/general` | 综合关键词搜索 | 整理模式为作品数组，原始模式为搜索条目数组 |
| POST | `/douyin/search/video` | 视频关键词搜索 | 整理模式为作品数组，原始模式为搜索条目数组 |
| POST | `/douyin/search/user` | 用户关键词搜索 | 用户对象数组 |
| POST | `/douyin/search/live` | 直播关键词搜索 | 直播搜索对象数组 |
| POST | `/douyin/hot` | 抖音热榜、娱乐榜、社会榜、挑战榜 | 含 `collection_time`、`boards` 的对象，见第 19 节 |

服务还提供 `GET /token`、`GET /settings`、`POST /settings`。本文不涵盖 `/tiktok/` 路由。

## 4. 通用请求参数

除 `/douyin/share` 外，所有抖音业务请求均继承以下参数：

| 参数 | JSON 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `cookie` | string | 否 | `""` | 非空时临时覆盖本次请求的 Cookie；通常省略，使用服务端已配置 Cookie |
| `proxy` | string | 否 | `""` | 非空时为本次请求指定代理地址；省略时使用已建立的服务端客户端及其代理配置 |
| `source` | boolean | 否 | `false` | `false` 返回项目整理的字段；`true` 返回采集条目的原始字段 |

`cookie`、`proxy` 不能传 JSON `null`。Cookie 是 `key=value; key2=value2` 形式的字符串。代理使用 HTTPX 支持的 URL，例如 `http://127.0.0.1:7890`、`socks5://127.0.0.1:7890`。

推荐将抖音 Cookie 统一配置在服务端 `.env` 的 `DOUYIN_COOKIE`，由其他项目只传 API Token。请求级 Cookie 不会重新推导完整的浏览器身份参数；更换账号或浏览器身份时应由服务端同步 Cookie、User-Agent 和浏览器参数。

**`source=true` 仍然使用本项目的响应外壳，`data` 是采集条目，不是抖音整份 HTTP 响应。** 例如评论接口返回原始评论对象数组，而不是带 `cursor`、`has_more`、`comments` 的抖音分页响应。

原始评论响应的条目结构示意如下，其他接口的原始字段由抖音决定：

```json
{
  "message": "获取数据成功！",
  "data": [
    {
      "cid": "7714335497253962545",
      "create_time": 1796443200,
      "text": "示例原始评论",
      "user": {"uid": "1234567890123456789", "nickname": "示例用户"}
    }
  ],
  "params": {
    "cookie": "", "proxy": "", "source": true,
    "detail_id": "7714211776660835619", "pages": 1, "cursor": 0,
    "count": 20, "count_reply": 3, "reply": false, "reply_pages": 1
  },
  "time": "2026-12-05 12:00:00"
}
```

可见原始模式的 `create_time` 通常是数字时间戳，用户资料位于 `user` 内；整理模式则使用 `create_timestamp` 保存时间戳，并把昵称等字段提取到评论对象上。

未声明的 JSON 字段默认会被 Pydantic 忽略，不一定触发报错。因此参数名应严格按本文使用，不能用 `id` 替代 `detail_id`，也不能用 `replyPages` 替代 `reply_pages`。

## 5. 统一响应与错误处理

### 5.1 数据响应

除分享链接和设置接口外，响应采用以下结构：

```json
{
  "message": "获取数据成功！",
  "data": [],
  "params": {},
  "time": "2026-12-05 12:00:00"
}
```

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `message` | string | 可翻译的结果描述，不能作为稳定错误码 |
| `data` | object / array / null | 单个对象、多条记录或未取得数据；具体形状见每个接口 |
| `params` | object / null | 经模型校验后、含默认值的请求参数；不是平台返回的下一页参数 |
| `time` | string | 服务端当前时间，格式 `YYYY-MM-DD HH:mm:ss`，没有时区偏移信息 |

没有统一的 `code`、`success`、`total`、`next_cursor` 或任务 ID 字段。一次请求结束后才返回本次采集的结果，不是异步任务或流式响应。

`params.cookie` 会回显请求体中的 Cookie，`params.proxy` 也会回显代理字符串。若省略请求 Cookie，回显通常为 `""`，不会因此展示服务端实际使用的环境 Cookie。调用方不要把含凭证的 `params` 原样记录到公开日志。

### 5.2 HTTP 状态与业务结果

| HTTP 状态 | 典型含义 | 客户端处理 |
| --- | --- | --- |
| 200 | 正常返回；也可能是空结果、采集失败、账号已存在、业务参数组合错误等 | 继续检查 `data` / `url`，不要只看 HTTP 状态 |
| 403 | API Token 缺失或不正确 | 检查 `token` 请求头和服务端允许列表 |
| 422 | 请求体不符合模型，例如缺少必填字段、页数为 0、枚举值不合法 | 修正请求，查看 `detail` 数组 |
| 404 / 405 | URL 不存在或 HTTP 方法不正确 | 检查路径、方法，业务接口使用 POST |
| 500 或网关错误 | 未处理异常、反向代理超时等 | 检查服务端日志；响应不保证是统一 JSON |

HTTP 200 下未获得数据的常见形状：

```json
{
  "message": "获取数据失败！",
  "data": null,
  "params": {
    "cookie": "",
    "proxy": "",
    "source": false,
    "detail_id": "7714211776660835619"
  },
  "time": "2026-12-05 12:00:00"
}
```

对于列表接口，`data=null` 或空数组都应作为本次未取得记录处理；当前接口不能总是区分“本来没有内容”和“Cookie、网络或平台校验导致失败”。部分中间页失败后也可能返回此前已采集的数据，返回列表不代表已经完整采集。`GET /token` 成功时的 `data=null` 是正常情况。

HTTP 422 示例：

```json
{
  "detail": [
    {
      "type": "greater_than",
      "loc": ["body", "pages"],
      "msg": "Input should be greater than 0",
      "input": 0,
      "ctx": {"gt": 0}
    }
  ]
}
```

## 6. 分享链接解析

**URL：`POST /douyin/share`**

功能：从分享文本中提取并访问链接，取得重定向后的完整链接。

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `text` | string | 是 | — | 分享文本或抖音链接 |
| `proxy` | string | 否 | `""` | 请求代理 |

该接口没有 `cookie`、`source` 参数。

请求：

```json
{"text": "https://v.douyin.com/EXAMPLE/"}
```

响应：

```json
{
  "message": "请求链接成功！",
  "url": "https://www.douyin.com/video/7714211776660835619",
  "params": {"text": "https://v.douyin.com/EXAMPLE/", "proxy": ""},
  "time": "2026-12-05 12:00:00"
}
```

失败时 `url=null`。该接口返回 `url`，不返回 `data`，也不直接返回结构化的视频 ID。

## 7. 单个作品详情

**URL：`POST /douyin/detail`**

通用参数之外：

| 参数 | 类型 | 必填 | 含义 |
| --- | --- | --- | --- |
| `detail_id` | string | 是 | 单个作品 ID，不是作品 URL |

请求：

```json
{"detail_id": "7714211776660835619", "source": false}
```

`source=false` 时，`data` 为第 14.1 节的单个作品对象；`source=true` 时为原始作品对象，常见字段为 `aweme_id`、`author`、`statistics`、`video` 等。作品不存在、不可访问或请求失败时可能返回 `data=null`。

接口提供媒体地址，不会向调用方返回 MP4 文件流，也不会在该 API 工作流中自动下载视频文件。

## 8. 账号作品与喜欢列表

**URL：`POST /douyin/account`**

通用参数之外：

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `sec_user_id` | string | 是 | — | 账号 `sec_uid`；也接受账号主页 URL，由服务端尝试提取 |
| `tab` | string | 否 | `"post"` | `post` 为发布作品，`favorite` 为喜欢列表；其他值会回退到 `post` |
| `earliest` | string / number / null | 否 | `null` | 最早发布日期；字符串格式 `YYYY/MM/DD` |
| `latest` | string / number / null | 否 | `null` | 最晚发布日期；字符串格式 `YYYY/MM/DD` |
| `pages` | integer / null | 否 | `null` | 只限制 `favorite` 的最大请求页数；省略时采用服务端 `max_pages` |
| `cursor` | integer | 否 | `0` | 起始平台游标，通常使用 0 |
| `count` | integer，>0 | 否 | `18` | 每页请求条数 |
| `max_count` | integer / null | 否 | `null` | 最大采集作品数量；建议设为正整数，null 表示不限制 |
| `sort` | integer | 否 | `0` | `0` 保持平台返回顺序，发布列表通常为发布时间倒序；`1` 将已取得的结果按点赞数倒序排列 |

日期缺省时，最早为 `2016/09/20`、最晚为服务端今天。非零数值日期参数表示相对天数，不是 Unix 时间戳：`latest=N` 为今天之前 N 天；`earliest=N` 为所选 latest 之前 N 天。数值 0 或空值使用默认日期范围。建议跨项目对接统一使用明确的日期字符串。无效日期字符串可能回退默认值，不一定返回 422。

请求：

```json
{
  "sec_user_id": "MS4wLjABAAAA_EXAMPLE",
  "tab": "post",
  "earliest": "2026/01/01",
  "latest": "2026/12/05",
  "count": 18,
  "max_count": 100,
  "sort": 0,
  "source": false
}
```

返回 `data` 为作品数组。`source=false` 使用第 14.1 节字段；`source=true` 返回原始作品条目，仍可能经过项目的日期过滤。

需要注意的当前行为：

- `tab=post` 时内部使用独立的较大页数预算，传入 `pages=1` 不能把发布列表限制为一页。应使用 `max_count` 和日期控制采集范围。
- `sort=1` 是本次已采集数据的本地排序，不代表在整个平台账号的全部作品中取得全局点赞前 N 名。
- 调用前会检查本地数据库的账号映射；若账号已存在，可能直接 HTTP 200、`data=null`，并返回“该账号已存在，无需重复添加”的说明。这种情况没有单独业务状态码。
- 发布作品等接口返回的记录可能少于 `max_count`，例如日期过滤、不可访问内容或数据提取规则导致条目被排除。

## 9. 合集作品

**URL：`POST /douyin/mix`**

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `mix_id` | string / null | 二选一 | `null` | 合集 ID |
| `detail_id` | string / null | 二选一 | `null` | 属于该合集的作品 ID，用于查找合集 ID |
| `cursor` | integer | 否 | `0` | 起始游标 |
| `count` | integer，>0 | 否 | `12` | 每页请求作品数 |

另支持通用参数。`mix_id` 与 `detail_id` 至少提供一个非空值；同时提供时优先 `mix_id`。两者均为空会返回 HTTP 200 的参数错误响应，不一定是 422。

```json
{"mix_id": "1234567890123456789", "count": 12, "source": false}
```

`data` 为作品数组。该请求模型没有 `pages`、`max_count` 字段；会按内部页数预算和平台 `has_more` 继续翻页。额外传入 `pages` 会被忽略。

## 10. 直播间数据

**URL：`POST /douyin/live`**

| 参数 | 类型 | 模型默认值 | 含义 |
| --- | --- | --- | --- |
| `web_rid` | string / null | `null` | 实际调用时应提供直播网页路径中的 ID，例如 `https://live.douyin.com/123456789012` 的 `123456789012` |

另支持通用参数。虽然模型允许省略 `web_rid`，当前抖音 API 路径应传入非空字符串；缺省或无效值不保证得到友好错误。不要将内部 `room_id` 或用户 `sec_uid` 当作 `web_rid`，该模型未开放这两项参数。

```json
{"web_rid": "123456789012", "source": false}
```

`source=false` 时 `data` 为第 14.4 节直播对象；`source=true` 时为原始直播接口对象。它提供数据和流地址，不会直接录制或推送媒体文件给调用方。

## 11. 评论与自动回复

**URL：`POST /douyin/comment`**

通用参数之外：

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `detail_id` | string | 是 | — | 视频/作品 ID，可使用视频搜索结果的 `id` |
| `pages` | integer，>0 | 否 | `1` | 顶层评论最大请求页数 |
| `cursor` | integer | 否 | `0` | 顶层评论起始游标 |
| `count` | integer，>0 | 否 | `20` | 每页请求的顶层评论数 |
| `reply` | boolean | 否 | `false` | 是否自动采集有回复的顶层评论下面的回复 |
| `reply_pages` | integer，>0 | 否 | `1` | 每条顶层评论分别使用的回复页数上限 |
| `count_reply` | integer，>0 | 否 | `3` | 每页请求的回复数 |

请求：

```json
{
  "detail_id": "7714211776660835619",
  "pages": 2,
  "count": 5,
  "reply": true,
  "reply_pages": 2,
  "count_reply": 3,
  "cursor": 0,
  "source": false
}
```

响应示例：

```json
{
  "message": "获取数据成功！",
  "data": [
    {
      "collection_time": "2026-12-05 12:00:00",
      "create_timestamp": 1796443200,
      "create_time": "2026-12-05 12:00:00",
      "cid": "7714335497253962545",
      "text": "示例顶层评论",
      "ip_label": "广东",
      "digg_count": 12,
      "reply_comment_total": 2,
      "reply_id": "0",
      "reply_to_reply_id": "0",
      "image": "",
      "sticker": "",
      "uid": "1234567890123456789",
      "sec_uid": "MS4wLjABAAAA_EXAMPLE",
      "unique_id": "example_user",
      "nickname": "示例用户",
      "mark": "示例用户",
      "signature": "",
      "user_age": -1
    },
    {
      "collection_time": "2026-12-05 12:00:00",
      "create_timestamp": 1796443201,
      "create_time": "2026-12-05 12:00:01",
      "cid": "7714335497253962546",
      "text": "示例回复",
      "ip_label": "浙江",
      "digg_count": 1,
      "reply_comment_total": 0,
      "reply_id": "7714335497253962545",
      "reply_to_reply_id": "0",
      "image": "",
      "sticker": "",
      "uid": "1234567890123456790",
      "sec_uid": "MS4wLjABAAAA_ANOTHER_EXAMPLE",
      "unique_id": "another_example_user",
      "nickname": "另一示例用户",
      "mark": "另一示例用户",
      "signature": "",
      "user_age": -1
    }
  ],
  "params": {
    "cookie": "",
    "proxy": "",
    "source": false,
    "detail_id": "7714211776660835619",
    "pages": 2,
    "cursor": 0,
    "count": 5,
    "count_reply": 3,
    "reply": true,
    "reply_pages": 2
  },
  "time": "2026-12-05 12:00:02"
}
```

`data` 是扁平数组，不是 `[{comment, replies: [...]}]` 的嵌套树。使用 `cid` 去重，按 `reply_id`、`reply_to_reply_id` 关联回复；保留原值以兼容平台的 `"0"`、空值等情况。整理后的评论对象不含统一的作品 ID 字段，调用方应自行为每批记录保存请求中的 `detail_id`。

`pages` 与 `reply_pages` 完全独立：上例最多请求 2 页顶层评论，每条有回复的评论最多再请求 2 页回复。达到平台末页会提前停止；`reply_comment_total` 是平台声明的回复总量，不是本次实际已获取数量。关闭回复时直接传 `reply=false`，不要把 `reply_pages` 设置为 0。

## 12. 单条评论的回复

**URL：`POST /douyin/reply`**

通用参数之外：

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `detail_id` | string | 是 | — | 所属作品 ID |
| `comment_id` | string | 是 | — | 顶层评论的 `cid` |
| `pages` | integer，>0 | 否 | `1` | 这条评论的回复最大请求页数 |
| `cursor` | integer | 否 | `0` | 回复起始游标 |
| `count` | integer，>0 | 否 | `3` | 每页请求回复数量 |

```json
{
  "detail_id": "7714211776660835619",
  "comment_id": "7714335497253962545",
  "pages": 2,
  "count": 3,
  "cursor": 0,
  "source": false
}
```

返回统一数据响应，`data` 为第 14.2 节的回复对象数组。这里使用 `count` 和 `pages`，不使用 `count_reply`、`reply_pages` 或 `reply`。

## 13. 搜索接口

### 13.1 四种搜索的公共参数

| 参数 | 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `keyword` | string | 是 | — | 非空搜索关键词 |
| `pages` | integer，>0 | 否 | `1` | 最大请求页数 |
| `offset` | integer，≥0 | 否 | `0` | 起始偏移；一般使用 0，后续由服务端根据平台游标翻页 |
| `count` | integer，≥5 | 否 | `10` | 每页请求条数，不保证平台精确返回该数量 |
| `channel` | 固定整数 | 否 | 由 URL 决定 | 综合 0、视频 1、用户 2、直播 3；建议省略 |

另支持 `cookie`、`proxy`、`source`。`count`、`pages` 在请求模型中没有配置上限；这不代表平台支持任意大值。应使用合理分页、小批量采集，而不是一次请求超大数量。

每个 URL 的 `channel` 是固定值，不能用 `/search/video` 加 `channel=2` 搜用户，该请求会返回 422。

### 13.2 综合搜索

**URL：`POST /douyin/search/general`**

返回综合搜索条目。整理模式会从支持的卡片中提取作品，未实现的卡片类型不会转成作品，所以原始条目数和整理后的作品数可能不同；一个卡片也可能包含多个作品。

额外筛选参数：

| 参数 | 默认值 | 允许值与含义 |
| --- | --- | --- |
| `sort_type` | 0 | 0 综合排序；1 最多点赞；2 最新发布 |
| `publish_time` | 0 | 0 不限；1 一天内；7 一周内；180 半年内 |
| `duration` | 0 | 0 不限；1 一分钟以内；2 一到五分钟；3 五分钟以上 |
| `search_range` | 0 | 0 不限；1 最近看过；2 还未看过；3 关注的人 |
| `content_type` | 0 | 0 不限；1 视频；2 图文 |

```json
{
  "keyword": "新能源汽车",
  "pages": 2,
  "count": 10,
  "sort_type": 0,
  "publish_time": 7,
  "duration": 0,
  "search_range": 0,
  "content_type": 1,
  "source": false
}
```

`source=false` 返回第 14.1 节作品数组。`source=true` 返回原始搜索条目数组，常见条目中包含 `aweme_info`，也可能包含其他卡片结构；不能假定每项本身就是作品对象。

### 13.3 视频搜索

**URL：`POST /douyin/search/video`**

额外筛选参数为综合搜索中的 `sort_type`、`publish_time`、`duration`、`search_range`，默认值和枚举相同；不支持 `content_type`。

```json
{
  "keyword": "新能源汽车",
  "pages": 5,
  "count": 20,
  "sort_type": 0,
  "publish_time": 0,
  "duration": 0,
  "search_range": 0,
  "source": false
}
```

该请求按每页 20 条、最多 5 页搜索，目标约 100 条，不保证完整返回 100 条，也不是搜索结果总数上限。默认只请求 1 页 10 条。前期实测设置 `pages=1,count=5` 时得到 5 条，是测试参数，不是接口固定限制。

返回的整理字段见第 14.1 节；使用每条记录的 `id` 作为评论接口的 `detail_id`。

### 13.4 用户搜索

**URL：`POST /douyin/search/user`**

| 参数 | 默认值 | 允许值与含义 |
| --- | --- | --- |
| `douyin_user_fans` | 0 | 0 不限；1 1000 以下；2 1000～1万；3 1万～10万；4 10万～100万；5 100万以上 |
| `douyin_user_type` | 0 | 0 不限；1 普通用户；2 企业认证；3 个人认证 |

```json
{
  "keyword": "新能源汽车",
  "pages": 1,
  "count": 10,
  "douyin_user_fans": 0,
  "douyin_user_type": 2,
  "source": false
}
```

`source=false` 返回第 14.3 节用户数组；账号采集需要其中的 `sec_uid`，作为 `/douyin/account` 的 `sec_user_id`。`source=true` 返回原始用户搜索条目，常见用户资料在 `user_info` 中。

### 13.5 直播搜索

**URL：`POST /douyin/search/live`**

使用搜索公共参数和通用参数，没有额外筛选字段。

```json
{"keyword": "新能源汽车", "pages": 1, "count": 10, "source": false}
```

`source=false` 返回直播搜索数组，含主播资料和 `room_id`，字段见第 14.4 节；不是 `/douyin/live` 的流地址响应。当前整理结果没有保证提供 `web_rid`，不能把 `room_id` 直接当成 `web_rid` 调用直播详情。

## 14. 整理后数据字段

本节针对 `source=false`。返回业务记录由提取器动态生成，未使用逐字段 Pydantic 响应模型约束；字段可能因平台原始数据缺失而成为空字符串、`-1`、空数组等。下表“常见类型”用于开发参考，不代表每项数据都满足严格类型。

`create_timestamp` 为 Unix 秒，`create_time`、`collection_time` 是服务端日期格式生成的文本，默认 `YYYY-MM-DD HH:mm:ss`，可随配置变化。`time` 外壳字段使用固定格式。服务端时区不在响应内显式标注。

### 14.1 作品对象

适用：作品详情、账号作品、合集、综合/视频搜索的整理结果。

| 字段 | 常见类型 | 含义 |
| --- | --- | --- |
| `id` | string | 作品 ID；用于后续 `detail_id` |
| `desc` | string | 作品描述，可能经过清理或裁剪 |
| `type` | string | 当前中文环境常见为“视频”“图集”“实况”；受语言配置影响 |
| `create_timestamp` | integer | 作品发布时间，Unix 秒，缺失时可能为 0 |
| `create_time` | string | 格式化发布时间 |
| `collection_time` | string | 本次采集时间 |
| `text_extra` | array[string] | 从作品中提取的话题名称 |
| `duration` | string | 时长，常见为 `HH:MM:SS` |
| `height`、`width` | integer | 媒体分辨率，缺失或非视频时可能为 -1 |
| `downloads` | string / array[string] | 视频为媒体 URL；图集/实况通常为多个图片或视频 URL |
| `uri` | string | 视频 URI 标识，不一定是可直接访问的 URL |
| `dynamic_cover`、`static_cover` | string | 动态/静态封面地址 |
| `share_url` | string | 项目构造的作品网页地址 |
| `uid` | string | 作者 UID |
| `sec_uid` | string | 作者 sec_uid |
| `unique_id` | string | 作者抖音号等标识，可能为空 |
| `nickname`、`mark` | string | 清理后的作者名称/记录标记 |
| `signature` | string | 作者签名 |
| `user_age` | integer | 作者年龄信息，缺失时可能为 -1 |
| `music_author`、`music_title`、`music_url` | string | 音乐作者、标题、播放地址 |
| `digg_count` | integer | 点赞数 |
| `comment_count` | integer | 平台声明的评论数，不等于本次已采集数量 |
| `collect_count`、`share_count`、`play_count` | integer | 收藏数、分享数、播放数，缺失时可能为 -1 |
| `tag` | array[string] | 平台分类标签 |
| `extra` | string | 额外信息，非空时可能是 JSON 文本，不能总当成 JSON 对象 |
| `is_top` | integer / boolean | 平台返回的置顶标识，常见 0/1 |

作品响应示例只展示部分字段：

```json
{
  "message": "获取数据成功！",
  "data": {
    "id": "7714211776660835619",
    "desc": "新能源汽车示例作品",
    "type": "视频",
    "create_timestamp": 1796443200,
    "create_time": "2026-12-05 12:00:00",
    "duration": "00:00:30",
    "height": 1920,
    "width": 1080,
    "downloads": "https://media.example.com/example.mp4",
    "nickname": "示例作者",
    "sec_uid": "MS4wLjABAAAA_EXAMPLE",
    "comment_count": 123,
    "is_top": 0,
    "share_url": "https://www.douyin.com/video/7714211776660835619"
  },
  "params": {"cookie": "", "proxy": "", "source": false, "detail_id": "7714211776660835619"},
  "time": "2026-12-05 12:00:00"
}
```

账号、合集和搜索则把该对象放在 `data` 数组中。媒体链接可能过期或需要请求头，不宜作为永久资源地址。

### 14.2 评论/回复对象

| 字段 | 常见类型 | 含义 |
| --- | --- | --- |
| `cid` | string | 评论/回复唯一标识，建议与作品 ID 一起作为业务去重键 |
| `text` | string | 评论文字 |
| `create_timestamp`、`create_time`、`collection_time` | integer / string | 发布时间戳、格式化发布时间、采集时间 |
| `ip_label` | string | IP 归属地，可能为“未知” |
| `digg_count` | integer | 点赞数，缺失时可能为 -1 |
| `reply_comment_total` | integer | 平台声明的回复总数，默认 0 |
| `reply_id` | string | 平台的父评论关联字段；顶层通常为 `"0"` 或空值 |
| `reply_to_reply_id` | string | 被回复的具体回复标识；可能为 `"0"` 或空值 |
| `image`、`sticker` | string | 提取出的评论图片、表情图片地址；不是完整附件数组 |
| `uid`、`sec_uid`、`unique_id` | string | 评论者标识 |
| `nickname`、`mark`、`signature` | string | 评论者昵称、记录标记、签名 |
| `user_age` | integer | 年龄信息，缺失时可能为 -1 |

不包含整理后的 `detail_id`，请在客户端关联保存。完整结构示例见第 11 节。

### 14.3 用户搜索对象

| 字段 | 常见类型 | 含义 |
| --- | --- | --- |
| `collection_time` | string | 采集时间 |
| `avatar` | string | 头像地址 |
| `nickname`、`signature` | string | 昵称、签名 |
| `uid`、`sec_uid`、`short_id`、`unique_id` | string | 用户标识；账号接口使用 `sec_uid` |
| `verify` | string | 个人认证信息，缺失时可能为“无” |
| `enterprise` | string | 企业认证信息，缺失时可能为“无” |
| `follower_count` | integer | 粉丝数，缺失时可能为 -1 |
| `total_favorited` | integer | 获赞数，缺失时可能为 -1 |

### 14.4 直播详情与直播搜索对象

`/douyin/live` 的整理对象：

| 字段 | 常见类型 | 含义 |
| --- | --- | --- |
| `status` | integer / string | 平台直播状态原值，不作跨版本枚举保证 |
| `nickname`、`title` | string | 主播昵称、直播标题 |
| `flv_pull_url` | object | 清晰度名称到 FLV 地址的映射，键名随平台变化 |
| `hls_pull_url_map` | object | 清晰度名称到 HLS 地址的映射，键名随平台变化 |
| `cover` | string | 封面地址 |
| `total_user_str`、`user_count_str` | string | 平台提供的累计/当前观众展示文本，可能是“1.2万”等，不能直接按整数解析 |

示例 `data`：

```json
{
  "status": 2,
  "nickname": "示例主播",
  "title": "示例直播间",
  "flv_pull_url": {"FULL_HD1": "https://media.example.com/live.flv"},
  "hls_pull_url_map": {"FULL_HD1": "https://media.example.com/live.m3u8"},
  "cover": "https://media.example.com/cover.jpg",
  "total_user_str": "1.2万",
  "user_count_str": "100"
}
```

`/douyin/search/live` 的整理对象字段为：`collection_time`、`avatar`、`nickname`、`signature`、`uid`、`sec_uid`、`short_id`、`verify`、`enterprise`、`room_id`。没有保证包含 `web_rid` 或直播流地址，也不包含用户搜索专有的 `follower_count`、`total_favorited`、`unique_id`。

## 15. 分页、导出与调用边界

### 15.1 分页行为

服务端在一次 HTTP 请求内完成多页采集，然后把结果合并返回。调用方通过 `pages` 控制预算，而不是每页都收到一个新 HTTP 响应。

| 接口 | 分页控制 |
| --- | --- |
| 搜索 | `pages`、`count`、起始 `offset`；内部还会保存平台 `search_id` |
| 顶层评论 | `pages`、`count`、起始 `cursor` |
| 自动回复 | 每条评论独立使用 `reply_pages`、`count_reply`；从回复游标 0 开始 |
| 单条回复 | `pages`、`count`、起始 `cursor` |
| 账号喜欢 | `pages` 或服务端 `max_pages`，另可设 `max_count` |
| 账号发布 | 使用日期和 `max_count` 控制；请求级 `pages` 不生效 |
| 合集 | 内部页数预算，模型没有开放 `pages` |

平台返回的游标不一定等于“当前游标 + count”。正常翻页应由服务端处理，不应在客户端简单累加。当前响应不提供下一页游标、`search_id`、是否完整结束等元数据，因此不支持通用、可靠的断点续传协议。不要将 `params.cursor` 当作下一页游标。

请求条数不是结果保证：平台可能返回更少数据、过滤不可见内容或提前停止；综合搜索的卡片提取还会改变输出条目数。跨请求应按作品 `id`、评论 `cid` 去重。

### 15.2 文件导出

主要对接方式是读取 JSON；CSV 是服务端副产物，不会作为 HTTP 附件返回，也没有文件下载 API。

服务端将 `Volume/settings.json` 中的 `storage_format` 配置为 `"csv"`、`"xlsx"` 或 `"sql"`，可选择对应写入器。`sql` 为 SQLite。留空使用空写入器。默认数据目录通常为 `Volume/Data/`，会受 `root` 配置影响。

- 搜索和评论/回复在 `source=false` 时会进入相应记录器；`source=true` 通常跳过整理和该记录器。
- 详情的整理路径使用详情记录器；账号、合集的 API 整理路径明确使用空写入器，因此不能把所有 API 都视为一定生成 CSV。
- 热榜在 `source=false` 时按榜单进入热榜记录器，使用服务端配置的存储格式；`source=true` 跳过该记录器。
- 分享、直播详情不通过上述 CSV 记录流程。
- CSV 采用追加写入，相同作品多次采集会重复追加；调用方需要自行去重。
- 响应没有导出路径字段，客户端不能从 JSON 得到文件路径。

### 15.3 耗时和并发

获取数据的请求之间当前有约 0.5～2 秒随机等待，网络请求还可能重试。开启自动回复时，总请求次数约为顶层页数加上所有回复线程的页数之和；它不是 `pages` 一项能够限制的。

调用方与反向代理应配置足够的超时，并使用任务队列或小批量调用。客户端超时后，当前接口没有任务 ID 可查询状态；重试可能重复采集、重复写文件。代码没有对外承诺 QPS、限流响应、任务取消或幂等键机制。

## 16. 完整对接示例

### 16.1 cURL：搜索视频

```bash
curl 'http://127.0.0.1:5555/douyin/search/video' \
  -H 'Content-Type: application/json' \
  -H 'token: YOUR_API_TOKEN' \
  --data '{"keyword":"新能源汽车","pages":2,"count":10,"source":false}'
```

### 16.2 cURL：采集评论和回复

```bash
curl 'http://127.0.0.1:5555/douyin/comment' \
  -H 'Content-Type: application/json' \
  -H 'token: YOUR_API_TOKEN' \
  --data '{"detail_id":"7714211776660835619","pages":2,"count":5,"reply":true,"reply_pages":2,"count_reply":3,"source":false}'
```

### 16.3 Python：搜索 → 视频 ID → 评论与回复

外部项目安装 `httpx`，配置客户端环境变量 `DOUYIN_API_BASE_URL` 和 `DOUYIN_API_TOKEN`。客户端不需要抖音 Cookie，也不需要自行生成 `a_bogus`。

```python
import json
import os

import httpx


def collect_topic(keyword: str) -> list[dict]:
    base_url = os.environ.get("DOUYIN_API_BASE_URL", "http://127.0.0.1:5555")
    headers = {"token": os.environ["DOUYIN_API_TOKEN"]}
    timeout = httpx.Timeout(180.0, connect=10.0)
    records = []

    with httpx.Client(base_url=base_url, headers=headers, timeout=timeout) as client:
        def call(path: str, payload: dict) -> list[dict]:
            response = client.post(path, json=payload)
            response.raise_for_status()
            envelope = response.json()
            data = envelope.get("data")
            if data is None:
                raise RuntimeError(f"{path}: 未取得数据；{envelope.get('message', '')}")
            if not isinstance(data, list):
                raise TypeError(f"{path}: 预期返回记录数组")
            return data

        videos = call(
            "/douyin/search/video",
            {"keyword": keyword, "pages": 1, "count": 5, "source": False},
        )
        video_ids = dict.fromkeys(str(video["id"]) for video in videos if video.get("id"))
        seen = set()
        for video_id in video_ids:
            comments = call(
                "/douyin/comment",
                {
                    "detail_id": video_id,
                    "pages": 2,
                    "count": 5,
                    "reply": True,
                    "reply_pages": 2,
                    "count_reply": 3,
                    "source": False,
                },
            )
            for comment in comments:
                comment_id = str(comment.get("cid") or "")
                key = (video_id, comment_id)
                if comment_id and key not in seen:
                    seen.add(key)
                    records.append({**comment, "detail_id": video_id})
    return records


records = collect_topic("新能源汽车")
with open("topic_comments.json", "w", encoding="utf-8") as output:
    json.dump(records, output, ensure_ascii=False, indent=2)
print(f"已保存 {len(records)} 条评论及回复")
```

示例采用遇到 `data=null` 就抛错的处理方式，便于调用项目区分未取得数据与正常记录数组；业务系统也可将该情况记录为待检查任务。HTTP 403/422、超时、非 JSON 响应等异常交由调用项目捕获处理，不应把它们默认为“没有评论”。180 秒是示例客户端超时，可按实际页数调整。

## 17. 配置管理接口

这些是服务端管理接口，不是主题采集链路所必需。它们使用相同 API Token，没有额外管理员角色。

### 17.1 `GET /settings`

不传请求体，返回当前参数对象，**没有** `message/data/params/time` 外壳。响应可能包含 Cookie、代理等敏感配置，不宜向其他项目的前端或用户暴露。

### 17.2 `POST /settings`

接收 `Settings` JSON 模型，更新当前进程参数，返回同样的设置对象。现有处理函数没有调用 `Settings.update()` 保存文件，因此不能假设该接口修改会在重启后保留；持久配置应由部署方维护 `.env` 和 `Volume/settings.json`。

常见请求：

```json
{"storage_format": "csv", "timeout": 15, "max_retry": 2}
```

更新过程会重建 HTTP 客户端，不适合作为每次采集前的准备请求，也不宜与采集请求同时执行。JSON 返回值是配置，不是导出文件。

完整参数类型和嵌套模型见配套 OpenAPI 中的 `Settings`，主要分组如下：

| 分组 | 字段 |
| --- | --- |
| 账号/合集任务 | `accounts_urls`、`accounts_urls_tiktok`、`mix_urls`、`mix_urls_tiktok`、`owner_url`、`owner_url_tiktok` |
| 路径和命名 | `root`、`folder_name`、`name_format`、`desc_length`、`name_length`、`date_format`、`split`、`folder_mode`、`truncate` |
| 写入和媒体选项 | `storage_format`、`music`、`dynamic_cover`、`static_cover`、`download`、`max_size`、`chunk`、`ffmpeg`、`live_qualities` |
| 网络和采集 | `cookie`、`cookie_tiktok`、`proxy`、`proxy_tiktok`、`twc_tiktok`、`timeout`、`max_retry`、`max_pages` |
| 平台与浏览器 | `douyin_platform`、`tiktok_platform`、`browser_info`、`browser_info_tiktok`、`run_command` |

多数标量设置接受 null，表示不更新；Cookie 的空值不会主动清空当前 Cookie。该接口不能更改 `API_TOKEN`、监听地址或端口。浏览器 UA 字段名为 `"User-Agent"`。线上返回不一定逐项包含所有运行时浏览器配置，应以部署方配置为准。

## 18. 已验证范围与代码依据

2026-12-05 使用用户配置的真实 Cookie 和 Chrome 158 User-Agent，验证了综合搜索、视频搜索、顶层评论、自动回复及对应 CSV 导出：视频搜索返回 5 条，搜索结果中的一个视频采集到 10 条顶层评论和 22 条回复；另一个视频采集到 10 条顶层评论和 4 条回复。详见 [真实测试报告](LIVE_TEST_RESULT.md)。其他路由已有代码实现，但未逐一证明当前平台都能成功返回数据。

同日新增的 `POST /douyin/hot` 已完成真实调用验证：`board=all` 返回抖音热榜 51 条、娱乐榜 50 条、社会榜 50 条、挑战榜 50 条，共 201 条整理记录。数量是本次快照的实测值，不是固定条数承诺。另有本地回归测试覆盖榜单选择、Token 鉴权、参数校验、原始/整理模式、部分榜单失败和空结果。

主题采集通过关键词搜索完成，没有已实现的独立 `#话题/挑战` 采集接口。挑战榜只提供热点词条，不等于采集挑战中的全部作品。当前也没有公开的账号粉丝/关注列表、评论发布、点赞、异步任务、导出文件下载等 API。内部存在某个采集类，不代表已经开放相应 HTTP 路由。

| 内容 | 代码位置 |
| --- | --- |
| 路由、认证依赖、响应分支 | `src/application/main_server.py` |
| Token 校验与允许列表 | `src/custom/function.py` |
| 请求参数和统一响应模型 | `src/models/` |
| 整理后的业务字段 | `src/extract/extractor.py` |
| 分页、签名、网络请求 | `src/interface/` |
| Cookie、运行时设置 | `src/config/settings.py`、`src/config/parameter.py` |
| 导出行为 | `src/storage/`、`src/application/main_terminal.py` |

对接方应保留对空数据、字段缺失、媒体地址过期和平台接口变更的处理；本文描述当前实现，不承诺采集全部搜索结果或全部评论。

## 19. 热榜接口

**URL：`POST /douyin/hot`**

获取抖音当前榜单快照。请求使用 JSON，沿用第 2 节的 `token` 请求头鉴权。传入 `{}` 默认获取抖音热榜。

### 19.1 请求参数

| 参数 | JSON 类型 | 必填 | 默认值 | 含义 |
| --- | --- | --- | --- | --- |
| `board` | string | 否 | `"hot"` | 榜单类型，见下表；不接受整数或 null |
| `source` | boolean | 否 | `false` | `false` 返回整理后的词条；`true` 保留原始词条字段 |
| `proxy` | string | 否 | `""` | 可选代理，省略时使用服务端已建立客户端的代理配置 |
| `cookie` | string | 否 | `""` | 兼容通用请求模型；现有热榜采集器明确使用空 Cookie 请求，此字段不用于热榜登录 |

| `board` | 榜单 | 采集范围 |
| --- | --- | --- |
| `hot` | 抖音热榜 | 仅请求该榜单 |
| `entertainment` | 娱乐榜 | 仅请求该榜单 |
| `society` | 社会榜 | 仅请求该榜单 |
| `challenge` | 挑战榜 | 仅请求该榜单 |
| `all` | 全部 | 依次请求上述四个榜单，合并后返回 |

该接口没有 `pages`、`count`、`offset` 参数，也不返回分页游标。结果数量取决于抖音当时返回的榜单内容；未声明的请求字段会被模型忽略。不要固定假设每榜恰好 50 条。

### 19.2 调用示例

```bash
curl 'http://192.168.1.230:5555/douyin/hot' \
  -H 'Content-Type: application/json' \
  -H 'token: YOUR_API_TOKEN' \
  -d '{"board":"all","source":false}'
```

将 IP 和 Token 替换为实际部署配置。只取抖音热榜时，将请求体改为 `{"board":"hot"}`；获取社会榜原始条目时使用 `{"board":"society","source":true}`。

### 19.3 返回值

下面是使用合成词条的结构示例；真实响应可能包含更多条目和榜单。

```json
{
  "message": "获取热榜数据成功！",
  "data": {
    "collection_time": "2026_12_05_12_00_00",
    "boards": [
      {
        "board": "hot",
        "name": "抖音热榜",
        "items": [
          {
            "position": "1",
            "sentence_id": "1234567890123456789",
            "word": "示例热点关键词",
            "video_count": "120",
            "event_time": "2026-12-05 11:30:00",
            "view_count": "3000000",
            "hot_value": "9000000",
            "cover": "https://example.com/hot-cover.jpg"
          }
        ]
      }
    ]
  },
  "params": {"cookie":"","proxy":"","source":false,"board":"hot"},
  "time": "2026-12-05 12:00:01"
}
```

| 返回字段 | 类型 | 含义 |
| --- | --- | --- |
| `data.collection_time` | string | 本次采集开始的服务端本地时间，格式固定为 `YYYY_MM_DD_HH_MM_SS` |
| `data.boards` | array | 成功取得非空数据的榜单列表 |
| `boards[].board` | string | 稳定榜单标识：`hot`、`entertainment`、`society`、`challenge`；建议用于程序判断 |
| `boards[].name` | string | 榜单显示名称，可能受服务端语言影响 |
| `boards[].items` | array | 该榜单词条；结构受 `source` 控制 |

`source=false` 时，每个词条包含以下整理字段：

| 词条字段 | 常见 JSON 类型 | 含义 |
| --- | --- | --- |
| `position` | string | 上游排名；缺失时通常为 `"-1"` |
| `sentence_id` | string | 热点词条 ID，建议按字符串处理；上游缺失时可能为空 |
| `word` | string | 热点关键词，可传给视频搜索的 `keyword` |
| `video_count` | string | 相关视频数量；缺失时通常为 `"-1"` |
| `event_time` | string | 上游事件时间，按服务端 `date_format` 格式化；不是本次采集时间 |
| `view_count` | string | 浏览数量；缺失时通常为 `"-1"` |
| `hot_value` | string | 热度值；缺失时通常为 `"-1"` |
| `cover` | string | 封面地址，可能为空或失效 |

`source=true` 时，`items` 保留上游 `data.word_list` 中的原始词条，包括数值形式的排名、数量、Unix 时间戳和嵌套的 `word_cover` 等；不保证各榜单字段完全一致。外层仍为本项目的 `message/data/params/time`，不是抖音完整响应。

### 19.4 空结果、导出和后续搜索

- `board=all` 时，空榜单或失败榜单会被省略，可能只返回部分榜单。调用方应比较 `boards[].board` 与期望集合；目前没有逐榜错误列表。
- 所选榜单均未取得非空数据时，返回 HTTP 200、`data=null`；不要仅根据 HTTP 状态判断采集成功。
- Token 缺失或无效时返回 HTTP 403；不支持的 `board` 返回 HTTP 422。
- `source=false` 会按现有热榜记录流程写入服务端配置的 CSV、XLSX 或 SQLite 等存储；未启用存储时仅返回数据。`source=true` 跳过热榜记录器，接口不返回文件附件。
- 热榜快照不提供历史榜单。需要历史记录时，由调用方定时采集并保存 `collection_time`、`board`、`sentence_id` 等字段。
- 从 `items[].word` 提取关键词后，调用 `/douyin/search/video` 搜索视频，再使用视频 ID 调用 `/douyin/comment` 采集评论。热榜本身不保证返回视频 ID。
