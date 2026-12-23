# 生产部署与备份 / Production deployment and backups

## 升级现有服务

1. 先在隔离目录用副本做恢复演练。停止旧进程，再在专用虚拟环境安装更新后的 `requirements.txt`。不要同时启动两份服务。
2. 默认监听 `127.0.0.1`。同机 HTTPS 反代可以沿用默认值。局域网直连需要在私有 `config.py` 中将 `APP_HOST` 设置为指定内网接口地址，并限制防火墙来源。不要把应用端口直接暴露到公网。
3. 使用 `python app.py --production` 启动单个 Waitress 进程。该入口先初始化数据库并启动一个定时备份线程。单独导入 `app:app` 不会执行这两步。`python app.py` 仅供本地开发。
4. 反代终止 TLS，校验 Host，覆盖外部转发头，按真实来源做限流。默认后端看到的是代理地址，同一代理后的用户可能共享应用登录锁定。保留 Bearer 请求头，禁用聊天流的响应缓冲，设置适当的长请求超时。避免记录授权回调参数。
5. 验收时检查登录、流式聊天、附件上传和下载。确认仅一个调度器运行，已生成新的完整与增量备份，且可在隔离目录恢复。

## 数据与依赖

- 使用专用低权限服务账户。Linux 在首次配置前设置 `umask 077`，systemd 使用 `UMask=0077`。检查已有配置、令牌缓存、数据库、上传和备份权限。新目录的权限设置不会收紧历史文件。Windows 用 ACL 授权服务账户。
- 完整 ZIP 和增量目录含实验数据、附件和聊天历史，归档本身未加密。使用加密存储与独立密钥管理，保留可信的异地副本。按保留策略清理完整恢复链，定期演练恢复并核对附件、会话和研究记录版本。
- 在与生产相同的平台和 Python 版本上，用独立工具环境运行 `pip-compile --generate-hashes -o requirements.lock requirements.txt`。审查并归档锁文件，在干净的部署环境运行 `python -m pip install --require-hashes -r requirements.lock` 和 `python -m pip check`。更新依赖时重新生成锁文件并回归测试。Dependabot 每周检查 pip 清单，随包前端库需另行核对版本。

## English

Stop the old service after a rehearsal with a copy of the data. Install the updated requirements in an isolated environment. Run one `python app.py --production` process to initialize SQLite, start one backup scheduler and serve via Waitress. Importing `app:app` alone skips initialization and scheduling. Use `python app.py` only for local development.

The default listener is now loopback. Put an HTTPS proxy on the same host. For direct LAN access explicitly set `APP_HOST` to a private interface and restrict access by firewall. Validate the host, replace forwarded headers, rate-limit at the proxy, preserve Bearer headers and disable buffering for chat. Clients behind a proxy can share the application login limit. Exclude OAuth callback parameters from access logs.

Run as a dedicated user with `umask 077` or equivalent ACLs. Review existing permissions separately. Backups are unencrypted archives. Encrypt storage and off-site copies, manage keys separately and retain complete restore chains. Test login, streaming, downloads and restoration of the new full and incremental backups including attachments, chat and journal history in an isolated directory.

Use pip-tools on a matching build platform to create and archive a reviewed lock file with hashes using the commands above. Verify installation with pip check and regression tests. Review the bundled frontend libraries separately from weekly pip updates.

[Flask deployment with Waitress](https://flask.palletsprojects.com/en/stable/deploying/waitress/) · [Waitress settings](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html)

## 反代和并发 / Proxy and concurrency

生产模式默认使用 16 个线程，可用 `APP_THREADS` 调整。长时间 AI 请求会各占一个线程。单层同机反代须先用 `proxy_set_header X-Forwarded-For $remote_addr;` 覆盖来访头，再设置 `TRUSTED_PROXY = "127.0.0.1"`。不使用受控反代时保持 `None`。Nginx 设置 `client_max_body_size 100m;`，应用请求上限为 100 MiB，包括 multipart 开销。升级时为 `SECRET_KEY` 独立生成至少 32 个字符，HTTPS 部署启用 `SESSION_COOKIE_SECURE = True`。停机时等待在途备份结束。

Production uses 16 worker threads by default. Set `APP_THREADS` to allow room for long AI requests. For a single trusted local proxy, overwrite the incoming header with `proxy_set_header X-Forwarded-For $remote_addr;` before setting `TRUSTED_PROXY = "127.0.0.1"`. Otherwise leave it unset. Use `client_max_body_size 100m;` in Nginx. The 100 MiB application limit includes multipart overhead. Generate an independent random `SECRET_KEY` of at least 32 characters and enable `SESSION_COOKIE_SECURE = True` on HTTPS. Allow running backups to finish at shutdown.
