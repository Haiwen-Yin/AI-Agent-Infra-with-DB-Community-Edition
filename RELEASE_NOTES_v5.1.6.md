# 川序 Chuanxu v5.1.6 · 2027-01-01

## HTTPS

新装或从 v5.1.5 升级时，先确定用户实际访问的域名或 IPv4 地址。监听所有网卡时，用 CX_SITE_HOST 指定访问地址。例如本机验证可执行 `CX_SITE_HOST=127.0.0.1 ./start_web_server.sh start`。重启时保留有效的站点证书。执行 `./start_web_server.sh tls status` 核对地址和指纹。自签证书需要独立核验并建立信任。已有 HTTPS 代理继续在代理侧终止 TLS，后端仅监听回环地址。

On installation or upgrade from v5.1.5, set CX_SITE_HOST to the client-facing DNS name or IPv4 address when binding all interfaces. Confirm the address and fingerprint with `./start_web_server.sh tls status`. Verify self-signed certificates independently before trusting them. Existing certificates are retained. Explicit HTTPS proxies keep the backend on loopback.

## 平台学习与 Desktop / Platform learning and Desktop

- 在 Dashboard 主导航顶部打开[平台学习指南](docs/platform-learning-delivery_zh.md)，按角色和目标筛选章节。滚动菜单时入口保持可见。
- Open [Platform learning](docs/platform-learning-delivery.md) at the top of the Dashboard navigation. Filter chapters by role and goal. The entry stays visible as you scroll the menu.
- Desktop 支持回车登录和发送，Shift+Enter 换行。消息提交后立即显示，Portal 回答通过服务端安全检查后分批显示。发送结果不确定时先核对历史。
- Press Enter to sign in or send in Desktop. Shift+Enter inserts a line break. Your message appears immediately. Portal displays replies in batches after server checks. Check history if delivery is uncertain.

## 运行与交付核对 / Operations and delivery review

- 管理员可在平台配置的运行概览中查看证书、数据库身份、容量、对象、索引及迁移记录。端口可达只证明 TCP 连接成功。
- Administrators can inspect certificates, database identity, capacity, objects, indexes and migration history in Runtime overview. Port checks establish TCP connectivity only.
- 交接参与人可对照当前验收条件核验证据。条件变更后需补证，人工核对不会自动批准任务。
- Participants can compare delivery evidence with the current criteria. Changed requirements need fresh evidence. A manual assessment does not grant approval.
- Portal 对并发请求和排队数据设限。连接中断后先核对历史记录，再决定是否重发。
- Portal limits concurrent streams and queued data. Check history before resending an interrupted message.
