# GitHub-OpenList-Sync

*Powered by AI*

**自动同步GitHub仓库到OpenList网盘**

*虽然这很神经，但真的很好玩*

## 用法

```bash
git clone https://github.com/TGBUG/GitHub-OpenList-Sync
cd GitHub-OpenList-Sync
cp example_config.yaml config.yaml
```

然后修改config.yaml

**启动**

```bash
python main.py
```

**若要单次运行，不启动管理面板**

```bash
python main.py --once
```

## Fork 仓库

默认会同步 fork 出来的仓库（`github.sync_forks: true`）。设为 `false` 可跳过 fork：
它们不会被上传，但 fork 在 GitHub 上依然存在，mirror-delete 不会因此删除任何数据；
此前已经同步过的 fork 目录也会保留。

## 数据安全（mirror_delete）

`mirror_delete` 只依据**正向的存在性证据**执行删除：一次完整、成功（HTTP 200）的
GitHub 列表里确实没有这一项。以下情况一律**不删除任何东西**：

- GitHub 返回 401 / 403 / 404 / 5xx，或网络异常、重试耗尽（含 token 失效）；
- 仓库列表分页中途失败（不会拿"前几页"当完整列表）；
- 文件树被 GitHub 截断（`truncated: true`）；
- 失败只发生在单个仓库时：该仓库本轮跳过删除，其他仓库照常同步；
- 本地过滤（黑名单/白名单）、`sync_private_repos` / `sync_forks` 开关
  ——这些仓库在 GitHub 上仍然存在，不会因为"不参与同步"而被删除。

额外的兜底是 **delete guard**：单次删除量达到 `delete_guard_min_count`（默认 5）
且超过已知条目的 `delete_guard_ratio`（默认 0.5）时，本次删除全部取消并报错。
确认 GitHub 侧无误后重跑即可；把 `sync.delete_guard_ratio` 设为 `1.0` 可关闭护栏。

故障会同时出现在日志、面板顶部横幅和 `--once` 的退出码（有错误时为 1）里，
不会静默发生。

设计与取舍见 [docs/adr/0001-fail-closed-mirror-delete.md](docs/adr/0001-fail-closed-mirror-delete.md)。

## 失败重试

上传失败的条目记录在 `data/failures.json`。面板上的 **Retry Failures** 会**立刻**
尝试重新上传这些条目，而不是清空记录后等下一次定时同步：

- 只有上传成功的条目才会从失败记录中移除；
- 仍然失败的条目保留，并更新错误信息和重试次数；
- 重试过程写入面板状态/日志；即使本轮重试没成功，也不会把失败静默丢掉。

## 测试

```bash
python3 -m unittest discover -s tests -v
```
