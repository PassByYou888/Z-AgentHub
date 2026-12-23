# source-data

本目录保存发布时使用的可复核摘要数据。

- `release_checks.json`：版本、测试结果、代码规模、图示数量与边界声明。

数据来自本地测试与源码统计，不包含模型权重、密钥、内部主机名或绝对路径。发布前如测试或代码规模变化，应同步更新本目录与 README 统计。

验证命令：`python -X utf8 -m unittest discover -s tests`。