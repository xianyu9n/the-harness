# Feishu / Lark

An application bot channel using the official SDK's WebSocket long connection. It needs
outbound HTTPS and WebSocket access; no public callback URL is required.

## Connect

Use Python 3.11 or newer in the same environment that runs The Harness:

```bash
python -m pip install -r packages/feishu/requirements.txt
the-harness install ./packages/feishu --link --yes
the-harness channels add feishu --app-id cli_YOUR_APP_ID --domain feishu --dm pairing
```

The channel form asks for the app secret and stores it as a Harness credential. Direct
space launches receive the secret through `HARNESS_FEISHU_APP_SECRET`. Select `lark` for
international Lark accounts; `feishu` selects `https://open.feishu.cn` and `lark` selects
`https://open.larksuite.com`.

Create a self-built application in the [Feishu developer console](https://open.feishu.cn/app)
or [Lark developer console](https://open.larksuite.com/app), enable its bot capability,
and select WebSocket long-connection event delivery. Subscribe to `im.message.receive_v1`.
Enable the permissions for each scenario you use:

| Scenario | Permission |
| --- | --- |
| Private messages to the bot | `im:message.p2p_msg:readonly` |
| Group mentions | `im:message.group_at_msg:readonly` |
| All group messages, including replies without an @ | `im:message.group_msg` |
| Sending and replying | `im:message:send_as_bot` |
| Listing the bot's chats | `im:chat:read` |

Publish the application with the approved permissions and make it available to the users
who will chat with it. Add the bot to each intended group. The channel must be running
while the console verifies the long connection. See the official
[message event](https://open.larkenterprise.com/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/message/events/receive)
and [Python SDK](https://github.com/larksuite/oapi-sdk-python) documentation.

The connection flow lets you select groups and bind the owner: send the displayed owner
code to the bot in a private message within ten minutes. No group is entered by default.

| Policy | Behavior |
| --- | --- |
| `dm=pairing` (default) | A stranger receives a code; the owner approves it within an hour |
| `dm=allowlist` | Only the owner and paired people are accepted |
| `dm=open` | Anyone may send private messages |
| `dm=off` | Strangers are ignored; the owner and paired people remain accepted |
| Group `mention` | Messages address the bot when they mention its ID or reply to its sent message |
| Group `all` | Every supported message addresses the bot |

Text and rich `post` messages are supported. Replies quote the incoming message and stay
in an existing topic when `thread_id` is present. Entered-group messages without a mention
are recorded with `addressed=false`; unentered-group messages are discarded. Both event IDs
and message IDs are deduplicated in a bounded in-memory cache across WebSocket reconnects.
The cache is reset on process restart.

Tenant tokens refresh in memory before expiry. Account JSON stores `identity`, `app_id`,
`domain`, `dm`, `groups`, `owner`, `paired`, `pending` and `owner_codes`; it never stores the
app secret or tenant token. A confirmed API rejection fails the action; a missing delivery
receipt is an unknown outcome and is not automatically resent.

## Direct space and offline checks

```bash
python -m harness.space.serve feishu --init --config /tmp/feishu.json \
  --app-id cli_YOUR_APP_ID --domain feishu --identity default --dm pairing
export HARNESS_FEISHU_APP_SECRET='YOUR_APP_SECRET'
python -m harness.space.serve feishu --config /tmp/feishu.json --listen ws://127.0.0.1:7900
```

From a development checkout:

```bash
python tools/check.py feishu
python -m unittest discover -s packages/feishu/tests
```

The tests use local platform fixtures and Agent Space Protocol connections. A live
Feishu/Lark round trip additionally requires an app, approved permissions, and a user.

## 飞书接入

在运行 The Harness 的 Python 3.11+ 环境中安装上面的依赖和频道包。创建飞书或 Lark
企业自建应用，启用机器人能力，选择长连接订阅 `im.message.receive_v1`，按上表申请单聊、
群聊、发消息和群列表权限，并发布应用。控制台验证长连接时需保持频道运行；然后将机器人
加入目标群。国内飞书选择 `domain=feishu`，国际 Lark 选择 `domain=lark`。

在频道连接流程中选择允许进入的群，再用自己的账号将十分钟内有效的主人码私聊发给机器人。
默认不进入任何群；`mention` 模式下被 @ 或回复时唤醒，`all` 模式每条消息都唤醒。
默认私聊策略 `pairing` 会给陌生人发送一小时内有效的配对码，由主人批准；`allowlist` 仅接受
主人和已配对的人，`open` 接受所有人，`off` 忽略陌生人。主人和已配对的人始终可以私聊。

支持文本、富文本 `post`、引用回复和已有话题内回复。已进入群中的非点名消息会被记录为
`addressed=false`，未进入的群消息直接丢弃。进程内同时按事件 ID 和消息 ID 去重，重连保留，
进程重启后清空。应用密钥通过凭据或环境变量提供；租户令牌只在内存中刷新，均不写入账号 JSON。
账号 JSON 保存身份、应用 ID、服务、私聊策略、群策略、主人、配对关系和有效期信息。
平台明确拒绝时返回失败；未收到可靠发送回执时返回未知，不自动重发。

上面的离线命令无需飞书凭据。真实收发验证需要已发布应用、相应权限和用户账号。
