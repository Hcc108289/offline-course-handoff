# 先体验｜Offline Course Handoff 0.1.0rc1
在解压后的源码根目录，用 Python 3.12 或 3.13 运行 `python -B examples/demo.py PROMETHEUS_DEMO`，打开 `PROMETHEUS_DEMO/00-start.html`。课程材料用纯虚构输入，工作者掉线和导出中断是演练；SQLite 状态、旧版和学生版的导出文件、核对和重启是真正发生的本地工作。
[中文快速开始](QUICKSTART.zh-CN.md) · [命令](COMMANDS.md) · [比较边界](COMPARISON.md) · [MIT 许可证](LICENSE)

也可在可信源码根构建再安装独立本地副本：`python -B tools/portable.py build . Prometheus.pyz`，将它实际输出的完整 SHA-256 作为 `python -B tools/portable.py install Prometheus.pyz SHA 新安装目录` 的第三个参数（命令中的 SHA）。这不改 PATH，不覆盖现有文件，不联网。工作区另建在所有 Git 仓库外；先读隐私和适用范围，不把收据或工作区发上网。这是私有上架准备候选，未发布。
