# 部署与数据

## 本地与升级

默认只监听 `127.0.0.1`。本机 HTTP 运行不需要配置文件。全新安装将数据保存在 `data/`，旧版根目录已有 `access.json`、`tournament.json` 或 `tournaments.json` 时继续使用原目录。`GUANDAN_DATA_FILE` 可指定赛事文件位置，其他数据与它放在同一目录。

- `admins.json` 存放本地管理员账号和加盐密码哈希。首次启动需在终端设置密码，最少 8 位。
- `access.json` 存放凭证和会话记录。管理员可签发、作废或删除凭证。
- `tournaments.json` 保存赛事、队伍和成绩。所有凭证共享同一份赛事列表。只读凭证能查看和导出，可管理凭证还能创建、修改和删除。旧版凭证保留管理权限。

升级前停服并备份整个数据目录和外部配置。切勿将真实数据或环境文件加入公开仓库。一次只运行一个服务进程，避免多个进程同时写入同一组 JSON 文件。

## Linux 服务示例

以下示例假定 Python 3.10+、systemd、Nginx 和独立的 `guandan` 系统用户已就绪。用实际域名替换 `guandan.example.com`。

1. 将 `server.py`、`backend/`、`web/` 部署到 `/opt/guandan/`，确保服务用户可读。
2. 将 [配置示例](../.env.example) 复制到 `/etc/guandan.env`，限制为管理员可读。该文件由 systemd 读取，Python 不会自动加载它。
3. 执行下方命令创建数据目录和初始管理员，看到启动信息后按 Ctrl+C 结束临时服务。
4. 将 [服务文件](guandan.service) 安装到 `/etc/systemd/system/`，执行 `sudo systemctl daemon-reload` 和 `sudo systemctl enable --now guandan`。
5. 如需 HTTP 验证证书，可先使用 [临时配置](guandan-http.nginx)。证书就绪后，换成 [HTTPS 配置](guandan.nginx)。两个配置只启用一个。将配置放在 Nginx 的 `http` 上下文并检查证书路径，执行 `sudo nginx -t` 通过后再重载。
6. 打开 `https://你的域名/admin`，生成所需权限的凭证。邀请链接使用当前访问域名。

```bash
sudo install -d -m 700 -o guandan -g guandan /var/lib/guandan
sudo -u guandan env GUANDAN_DATA_FILE=/var/lib/guandan/tournaments.json \
  /usr/bin/python3 /opt/guandan/server.py --port 8790
```

仅 HTTPS 部署启用 `GUANDAN_SECURE_COOKIE=1`。旧部署的 `GUANDAN_USERS` 或 `GUANDAN_ADMIN_USER` 与 `GUANDAN_ADMIN_PASSWORD_HASH` 组合仍可使用，优先于本地账号。不要把密码明文写入这些变量。

## 离线数据

离线模式使用浏览器本地存储，与服务端互不同步。清除浏览器数据、切换浏览器或移动 HTML 文件可能使本地记录无法访问。正式比赛建议使用 Python 服务并备份数据。
