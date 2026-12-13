# 可选示例 / Optional example

> Installed product: **Chuanxu Community Edition**; supported backends: **oracle, pg, yashandb**; edition: **Community**; license: **Apache-2.0**. Other backends and Enterprise-only capabilities discussed below describe differences; they do not extend this package's scope.

新装不会创建示例用户、智能体或业务记录。请在独立演示环境中按需创建一条示例，避免向业务环境导入测试数据。

1. 注册并激活一个测试 Agent，使用已有的演示域和获准工作区。
2. 用该 Agent 的身份保存一条私有记忆，内容为“示例订单 A17 的验收条件是签收确认”。按返回的 ID 读回，核对正文与所有者。
3. 如需共享知识，通过知识候选入口提交原始来源与修订，由有权审阅者审核后发布。发布前后分别用有权读取的身份检查可见范围。
4. 结束时按记录 ID 退役示例知识和私有记忆，再停用测试 Agent。保留相关审计记录。

升级时保留原有业务数据。不要直接执行旧版示例 SQL，或根据名称批量删除已有记录。

Fresh installations create no sample users, Agents or business records. Use an isolated demonstration environment.

1. Enroll and activate a test Agent in an existing demonstration domain with access to a workspace.
2. As that Agent, save a private memory containing “Example order A17 requires delivery confirmation.” Read it back by the returned ID and verify the text and owner.
3. For shared Knowledge, submit the original source and revision through candidate intake. Have an authorized reviewer approve publication. Check visibility with an authorized reader before and after publication.
4. Retire the example Knowledge and private memory by ID and offboard the test Agent. Keep the audit records.

Upgrades preserve business records. Avoid legacy sample SQL and bulk deletion by name.
