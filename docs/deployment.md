# 生产部署与备份 / Production deployment and backups

## 升级现有服务

服务端要求 **Python 3.11 及以上**和 **Pillow 13.0.0 及以上**。切换前用服务实际使用的解释器运行 `python --version`。如果版本过低，请用 Python 3.11 或更新版本新建虚拟环境，重新安装依赖并用数据副本验证。切换时将启动命令指向新环境的 Python。

1. 先在隔离目录用副本做恢复演练。停止旧进程，再在专用虚拟环境安装更新后的 `requirements.txt`。不要同时启动两份服务。
2. 默认监听 `127.0.0.1`。同机 HTTPS 反代可以沿用默认值。局域网直连需要在私有 `config.py` 中将 `APP_HOST` 设置为指定内网接口地址，并限制防火墙来源。不要把应用端口直接暴露到公网。
3. 使用 `python app.py --production` 启动单个 Waitress 进程。该入口先初始化数据库并启动一个定时备份线程。单独导入 `app:app` 不会执行这两步。`python app.py` 仅供本地开发。
4. 反代终止 TLS，校验 Host，覆盖外部转发头，按真实来源做限流。默认后端看到的是代理地址，同一代理后的用户可能共享应用登录锁定。保留 Bearer 请求头，禁用聊天流的响应缓冲，设置适当的长请求超时。避免记录授权回调参数。
5. 验收时检查登录、流式聊天、附件上传和下载。确认仅一个调度器运行，已生成新的完整与增量备份，且可在隔离目录恢复。

## 数据与依赖

- 使用专用低权限服务账户。Linux 在首次配置前设置 `umask 077`，systemd 使用 `UMask=0077`。检查已有配置、令牌缓存、数据库、上传和备份权限。新目录的权限设置不会收紧历史文件。Windows 用 ACL 授权服务账户。
- 完整 ZIP 和增量目录含实验数据、附件和聊天历史，归档本身未加密。使用加密存储与独立密钥管理，保留可信的异地副本。按保留策略清理完整恢复链，定期演练恢复并核对附件、会话和研究记录版本。
- 在与生产相同的平台和 Python 版本上，用独立工具环境运行 `pip-compile --generate-hashes -o requirements.lock requirements.txt`。审查并归档锁文件，在干净的部署环境运行 `python -m pip install --require-hashes -r requirements.lock` 和 `python -m pip check`。更新依赖时重新生成锁文件并回归测试。随包前端库需另行核对版本。
- Dependabot 每周检查 pip 清单。[版本更新策略](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference#versioning-strategy)保留已允许新版的范围。新环境仍可能安装允许范围内的新主版本。安全告警需要在 GitHub 仓库设置中单独启用，按实际部署的锁文件核对公告。
- 图片预览和 AI 读图会解码 TIFF。Pillow 13.0.0 包含 [TIFF 解码修复](https://github.com/advisories/GHSA-462x-pgg6-55fp)，[不再支持 Python 3.10](https://pillow.readthedocs.io/en/stable/installation/python-support.html)。升级时重新生成旧锁文件，迁移前避免处理不可信 TIFF。
- 体系研究记录的服务端插图鉴权与外部提案占位符校验依赖纯 Python 的 `markdown-it-py` 与 `mdit-py-plugins`（与前端内置 `markdown-it` + `dollarmath` 语义对齐）。升级后须在服务虚拟环境中运行 `python -m pip install -r requirements.txt` 并重新生成锁文件，随后执行全量测试验证。
- 升级到 OpenAI SDK 3.x 时，按 [HTTPX2 迁移说明](https://github.com/openai/openai-python/blob/main/httpx2.md)核对操作系统的 CA 证书和反代连接，再验证流式聊天和识别。项目仍直接使用 `httpx`。

## English

The server requires **Python 3.11 or later** and **Pillow 13.0.0 or later**. Run `python --version` with the service interpreter before upgrading. If it is too old, create a new virtual environment with Python 3.11 or later, reinstall dependencies and test with a copy of the data. Point the service command to the new interpreter when switching over.

Stop the old service after a rehearsal with a copy of the data. Install the updated requirements in an isolated environment. Run one `python app.py --production` process to initialize SQLite, start one backup scheduler and serve via Waitress. Importing `app:app` alone skips initialization and scheduling. Use `python app.py` only for local development.

The default listener is now loopback. Put an HTTPS proxy on the same host. For direct LAN access explicitly set `APP_HOST` to a private interface and restrict access by firewall. Validate the host, replace forwarded headers, rate-limit at the proxy, preserve Bearer headers and disable buffering for chat. Clients behind a proxy can share the application login limit. Exclude OAuth callback parameters from access logs.

Run as a dedicated user with `umask 077` or equivalent ACLs. Review existing permissions separately. Backups are unencrypted archives. Encrypt storage and off-site copies, manage keys separately and retain complete restore chains. Test login, streaming, downloads and restoration of the new full and incremental backups including attachments, chat and journal history in an isolated directory.

Use pip-tools on a matching build platform to create and archive a reviewed lock file with hashes using the commands above. Verify installation with pip check and regression tests. Review the bundled frontend libraries separately. Weekly [Dependabot version updates](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference#versioning-strategy) preserve ranges that already allow the release. Fresh installs can still select a new major version. Enable security alerts separately in GitHub and check advisories against the deployed lock file.

Previews and AI image processing decode TIFF files. Pillow 13.0.0 includes the [TIFF decoder fix](https://github.com/advisories/GHSA-462x-pgg6-55fp) and [drops Python 3.10 support](https://pillow.readthedocs.io/en/stable/installation/python-support.html). Regenerate any existing lock file when upgrading and avoid untrusted TIFF files until migration.

Server-side journal image authorization and external proposal placeholder validation use pure-Python `markdown-it-py` and `mdit-py-plugins` (aligned with the bundled browser `markdown-it` + `dollarmath` parser). Run `python -m pip install -r requirements.txt` in the service environment when upgrading, regenerate any lock file, and run the test suite to verify parity.

When moving to OpenAI SDK 3.x, check system CA certificates and proxy connections against the [HTTPX2 migration guide](https://github.com/openai/openai-python/blob/main/httpx2.md). Verify chat streaming and image recognition. The application still imports `httpx` directly.

[Flask deployment with Waitress](https://flask.palletsprojects.com/en/stable/deploying/waitress/) · [Waitress settings](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html)

## 反代和并发 / Proxy and concurrency

生产模式默认使用 16 个线程，可用 `APP_THREADS` 调整。长时间 AI 请求会各占一个线程。单层同机反代须先用 `proxy_set_header X-Forwarded-For $remote_addr;` 覆盖来访头，再设置 `TRUSTED_PROXY = "127.0.0.1"`。不使用受控反代时保持 `None`。Nginx 设置 `client_max_body_size 100m;`，应用请求上限为 100 MiB，包括 multipart 开销。升级时为 `SECRET_KEY` 独立生成至少 32 个字符，HTTPS 部署启用 `SESSION_COOKIE_SECURE = True`。停机时等待在途备份结束。

Production uses 16 worker threads by default. Set `APP_THREADS` to allow room for long AI requests. For a single trusted local proxy, overwrite the incoming header with `proxy_set_header X-Forwarded-For $remote_addr;` before setting `TRUSTED_PROXY = "127.0.0.1"`. Otherwise leave it unset. Use `client_max_body_size 100m;` in Nginx. The 100 MiB application limit includes multipart overhead. Generate an independent random `SECRET_KEY` of at least 32 characters and enable `SESSION_COOKIE_SECURE = True` on HTTPS. Allow running backups to finish at shutdown.
