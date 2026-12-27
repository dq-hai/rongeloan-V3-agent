# 融e贷 Java 服务

使用 Java 21 和 Maven 3.9，在项目根目录运行。

```powershell
mvn -f backend/pom.xml clean package
java -jar backend/rongedai-app/target/rongedai-app-1.0.0-SNAPSHOT.jar
```

未配置 Maven PATH 时可用 IDE 自带的 mvn.cmd。使用独立本地仓库时给 Maven 添加 "-Dmaven.repo.local=$PWD/.local/m2"。项目本机编译样例见 scripts/build-backend.ps1。

- 开发环境默认绑定 127.0.0.1:8080。GET /api/v3/health 供 V3 探测。businessReady 为 false 时只可验证服务连通性。
- 浏览器打开 /swagger-ui/index.html 调试，/v3/api-docs 返回 OpenAPI。/actuator/health 用于运维。
- SPRING_PROFILES_ACTIVE 可选 dev、test、prod。test 使用随机端口。prod 关闭接口文档且默认同源。RONG_BIND、RONG_PORT 控制监听，RONG_ALLOWED_ORIGINS 为逗号分隔的完整可信来源，拒绝通配符。
- 成功 JSON 按 V3 接口直接返回对象。错误返回 HTTP 状态和 code、error、message、requestId。接受最多 64 个 ASCII 字母数字、点、下划线或横线组成的 X-Request-ID，其他值生成新编号。请求日志只记录请求编号、方法、状态和耗时。
- 业务密钥由进程环境传入。禁止在 yml、代码或命令行中保存真实口令。本机离线服务继续由 v3/start.cmd 启动。

## 数据库环境

仅 dev 和 test 可单独验证无数据库的接口层。SPRING_PROFILES_ACTIVE=dev,db 用于集成开发，prod 强制读取 RONG_DB_URL、RONG_DB_USER、RONG_DB_PASSWORD 并执行 Flyway。必须指向专用空库，不能指向旧服务或共享库。连接示例 jdbc:mysql://127.0.0.1:13306/rongedai?sslMode=REQUIRED&connectionTimeZone=UTC。部署时配置可信证书并启用 VERIFY_IDENTITY。初始化仅含部门、岗位、权限和默认关闭的审批配置。

从项目根目录执行 python tests/backend_smoke.py 验证本机 JAR。运行 python tests/db_smoke.py 可在独立 MySQL 目录验证生产配置，设置 MYSQL_TEST_HOME 指向免安装版 MySQL 8.4 根目录，默认 .local/mysql-8.4.11-winx64。使用测试专用 .local/db84 路径和随机回环端口。不要将现有数据库目录放到此路径。

## 身份与权限

prod 和带 db 的开发环境还须通过 RONG_JWT_SECRET 注入至少 32 字节随机数据的 Base64 值。密钥存放在服务端的凭据管理环境中，不能传给浏览器。首次部署可设置 RONG_BOOTSTRAP_USER（六位数字）和 RONG_BOOTSTRAP_PASSWORD（至少 12 个字符，最多 72 个 UTF-8 字节）初始化系统管理员，成功后撤去两项引导变量。重复启动不会修改已有管理员口令。部署时请只在首次引导成功后开放访问。

相对路径均以 /api/v3 为前缀。请求体为 JSON，登录后使用 Authorization 请求头携带 Bearer 访问令牌。系统不使用浏览器 Cookie 认证。

| 路径 | 操作 |
| --- | --- |
| POST /identity/auth/register | name、password。随机分配六位员工号，初始 PENDING，无角色。 |
| POST /identity/admin/login | username、password。返回 token、refreshToken 和 user。 |
| POST /identity/refresh | 使用 refreshToken 换一对新令牌，撤销旧会话。 |
| GET /identity/me 和 /identity/logs | 本人资料和最近 50 条个人记录。 |
| POST /identity/auth/change-password | oldPassword、newPassword。撤销本人所有会话。 |
| POST /identity/logout | 撤销当前会话。 |
| GET /staff 和 /staff/options | 管理员查询员工与当前部门、角色、权限。 |
| POST /staff/departments | 新建部门，参数 name。 |
| PUT /staff/{id} | 提交 status（ACTIVE 或 FROZEN）、departmentId、role，不能修改本人。变更后撤销该员工全部会话。 |
| POST /staff/{id}/revoke | 强制该员工所有会话下线。 |
| POST /staff/{id}/reset-token | 管理员核对身份后签发 15 分钟一次性重置码，通过单独可信渠道交付。 |
| POST /identity/auth/reset-password | token、newPassword。重置成功后撤销会话和重置码。 |

访问令牌有效期 15 分钟，刷新凭证 7 天，数据库保存刷新凭证摘要。账号连续 5 次密码错误锁定 15 分钟。单进程以来源地址按分钟限制身份写入 40 次及总请求 600 次。多实例需在网关或 Redis 统一限流。常规用户只能查看本人操作。正式端不接受演示身份凭据，V3 页面接入列在 P9。
