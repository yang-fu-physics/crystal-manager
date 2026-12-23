# 备份与恢复 / Backup and Restore

[English](#english)

备份覆盖整个 SQLite 数据库，包含样品、体系研究记录（含全部版本及独立插图）、聊天会话、消息和操作卡片状态。上传文件也会备份；Microsoft To Do 云端任务不属于本地备份范围。在 POSIX 环境下，新建的上传/备份目录及备份归档与清单默认收紧为 `0700`/`0600` 权限。更多生产运维与加密存储建议见[生产部署与备份说明](deployment.md)。

启动时先执行完整备份，再执行增量备份；之后默认每 24 小时增量、每 7 天完整备份。完整备份打包数据库及全部上传文件。每次增量保存完整数据库快照、附件新增 / 修改内容及删除记录，并记录所属完整基线和前序增量。首次使用或升级旧格式时，会先建立新的完整基线。

## 恢复规则

恢复到某个备份时间点时，自动选择该时间点之前最近的完整备份，再按顺序应用之后的所有增量。也可指定完整备份，恢复到该基线所属恢复链的最后一个时间点（下一份完整备份之前），或明确指定链内目标。

工具先展示完整基线、增量顺序和覆盖目标，输入 `y` 后才执行。在临时目录重建文件并检查恢复链、文件及数据库，通过后替换目标数据，清除目标时间点之后残留的附件。缺失增量或备份损坏时会报错。

**恢复前必须停止应用，恢复完成后重新启动。** 聊天操作的确认 / 撤销期限仍按原生成时间计算，恢复不会续期；且这些操作凭据与登录会话均由 `SECRET_KEY` 签名，轮换或跨机恢复时重新生成 `SECRET_KEY` 会使未过期的登录、待确认方案和撤销凭据失效（如需保留，请安全迁移原 `SECRET_KEY`）。

## 配置

`config.py.example` 已包含以下设置；已有部署请检查自己的 `config.py`：

```python
BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
FULL_BACKUP_FOLDER = os.path.join(BASE_DIR, "full_backups")
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 100000
FULL_BACKUP_INTERVAL_HOURS = 168
FULL_BACKUP_KEEP_COUNT = 10
```

完整备份至少保留 1 份。增量数量是清理目标；仍被保留基线依赖的增量不会删除，因此可能暂时超过 `BACKUP_KEEP_COUNT`。转移备份时，应同时保留所需完整 zip 和之后的整段增量目录。

## 命令行工具

```bash
# 查看备份，复制实际时间戳 / 文件名
python restore_backup.py list

# 立即备份
python restore_backup.py backup
python restore_backup.py full-backup

# 恢复到最新可用时间点：自动完整基线 + 后续增量
python restore_backup.py restore

# 恢复到指定时间点
python restore_backup.py restore 2026-10-18_22-00-00_123456

# 指定完整基线，叠加其恢复链内的后续增量
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip

# 指定完整基线和链内目标
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip 2026-10-18_22-00-00_123456

# 交互式菜单
python restore_backup.py
```

## 校验与兼容性

- 备份发布前和恢复替换前都会核对数据库中的样品附件和聊天图片。若备份期间文件被删除导致清单不完整，本次备份会失败，请重新备份。新增的增量附件会记录 SHA-256，恢复时逐个校验；旧增量没有校验值，仍可按原规则读取。
- 新备份记录源附件目录，恢复到其他位置时会同步更新恢复数据库里的附件路径。旧版跨机迁移支持从原路径中的 `uploads/` 目录定位文件。无法确定原目录或清单中缺少文件时，恢复会在替换现有数据前停止。
- 新备份时间戳包含微秒，以 `list` 输出为准。原来的 `python restore_backup.py <时间戳>` 命令和秒级旧时间戳仍可使用。
- 旧格式备份在有完整基线时仍可读取；旧增量没有前序及删除记录，无法验证中间是否缺失，也无法还原当时未记录的附件删除，恢复前会提示该限制。新生成的恢复链包含这些记录。

---

## English

Backups include the entire SQLite database with samples, family journals (including all versions and embedded journal images), conversations, messages, and operation card states. Uploaded files are also backed up. Microsoft To Do cloud tasks are outside the local backup scope. On POSIX systems, newly created upload/backup directories and backup archives/manifests are restricted to `0700`/`0600`. See [production deployment and backups](deployment.md#english) for service permissions and encrypted storage practices.

Startup runs a full backup followed by an incremental backup. The default intervals are 24 hours for incrementals and 7 days for full backups. A full archive contains the database and every upload. Each incremental contains a complete database snapshot, added/modified attachments, deletion records, and links to its full baseline and previous incremental. The first incremental, including after an upgrade from the old format, creates a full baseline if needed.

### Restore Rules

A restore selects the latest full backup at or before the requested backup timestamp, then applies every subsequent incremental in order. You can also select a full archive and restore through the last incremental in its chain, stopping before the next full backup, or choose a target within that chain.

The CLI previews the full baseline, ordered incrementals, and destination paths before requiring `y`. Files are rebuilt in a temporary directory and the chain, files, and database are checked before replacing the destination data. Attachments left over from a later state are removed. Missing incrementals or damaged backups cause an error.

**Stop the application before restoring and restart it afterward.** Restoring chat actions preserves their original confirmation/undo expiration times. Because sessions, pending confirmations, and undo links are signed with `SECRET_KEY`, rotating or regenerating `SECRET_KEY` during a cross-machine restore invalidates unexpired tokens (migrate the original `SECRET_KEY` securely if you need to preserve them).

### Configuration

`config.py.example` includes these settings; check your existing `config.py` when upgrading:

```python
BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
FULL_BACKUP_FOLDER = os.path.join(BASE_DIR, "full_backups")
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 100000
FULL_BACKUP_INTERVAL_HOURS = 168
FULL_BACKUP_KEEP_COUNT = 10
```

Keep at least one full backup. The incremental count is a cleanup target: increments required by retained baselines are protected, so the count can temporarily exceed `BACKUP_KEEP_COUNT`. When transferring backups, retain the required full zip and its entire subsequent incremental chain.

### CLI Utilities

```bash
# List backups; copy actual timestamps / filenames from this output
python restore_backup.py list

# Create a backup immediately
python restore_backup.py backup
python restore_backup.py full-backup

# Restore the latest available point: full baseline + subsequent incrementals
python restore_backup.py restore

# Restore a specific backup point
python restore_backup.py restore 2026-10-18_22-00-00_123456

# Choose a full baseline and apply subsequent incrementals in its chain
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip

# Choose a full baseline and a target within its chain
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip 2026-10-18_22-00-00_123456

# Interactive menu
python restore_backup.py
```

### Integrity & Compatibility

- Before publishing a backup or replacing live data, the application checks that the files referenced by sample and chat records are present. Retry if a concurrent deletion interrupts a backup. New incremental backups store SHA-256 checksums for copied files. Restore verifies these checksums when available and still accepts older increments.
- New backups record the source upload directory. Restore updates attachment paths in the restored database to point to the destination. For older backups moved between machines, the original path must contain an `uploads/` directory. Unresolved or missing attachments stop the restore before live data is replaced.
- New timestamps include microseconds; use the exact values from `list`. The original `python restore_backup.py <timestamp>` form and older second-resolution timestamps remain supported.
- Legacy backups remain readable when a full baseline is available. Old incrementals lack predecessor links and deletion records, so missing steps cannot be verified and historic attachment deletions cannot be reconstructed. The CLI warns before restoring those increments. New backup chains include these records.
