# Offline Course Handoff · 中文快速开始

这个离线工具演练如何交一份**虚构课程包**：整理名册、建材料目录、汇总复核，并在明确批准后另存文件。停机和换工位不会自动重来；交付回执不清楚时，先核对，不盲重发。材料目录不是完整课件。

## 一条命令体验

解压后在源码目录，用 Python 3.12 或 3.13 运行：

```sh
python -B examples/demo.py PROMETHEUS_DEMO
```

打开新目录里的 **00-start.html**。保留文件夹内的相对位置，链接才能打开。已有目录不会覆盖。

1. 模拟目录工位掉线，另一个工位接手；迟到提交被明确拒绝。暂停阻止新领取，已领名册仍可完成。
2. 旧版文件已写，但模拟回执丢失。在旧交付未核清前，系统拒绝重发和修订。确认原文件后，才接受“学生版不附教师答案”的新目标。
3. 名册规则不变，保留已验收名册；目录、汇总和复核重做。新版等单独批准后写到新的版本目录。最后两份文件都能复核，只有学生版供本次合成任务交付。

文件、记账、阻塞和核验确实运行了。工位和故障是演练，不是正在执行的真实模型或外部代理。批准也只是本地演练，程序没有发任何文件。每次领取成功扣一个演练单位，掉线不退，批准和导出不扣这一预算。演练单位不等于实际费用或时长。

## 可选：安装本地便携版

在可信源码目录生成并安装本地归档。不需要联网或软件包仓库：

```sh
python -B tools/portable.py build . Prometheus.pyz
python -B tools/portable.py install Prometheus.pyz SHA_FROM_BUILD LocalInstall
```

把 SHA_FROM_BUILD 换成第一条输出的完整摘要。使用新文件和新目录；安装会核对摘要，不覆盖。自己编写合成输入时，把输入和工作目录放在任何仓库之外、不共享也不自动同步的私有目录。用已安装归档的绝对路径运行，具体示例见 [README](README.md#operate-the-local-workflow)。

## 中断之后看哪里

在同一源码目录运行 `python -B -m prometheus_course status PROMETHEUS_DEMO/workspace` 看当前状态和剩余额度，再用 `verify` 核对持久记录。如果交付为 `UNKNOWN`，先用 `reconcile` 核对预定本地目标；找不到文件或指纹冲突时不要盲重发。命令退出成功也可能仍是未知。完整手工步骤见 [README](README.md#operate-the-local-workflow)。

当前范围只接受合成输入。不要把真实名册、原件、SQLite 工作目录或收据放进拟公开的仓库。仓库候选未上传，许可证未选定。Linux Python 3.12 与 3.13 有实际运行，未声称通过 Windows 或手机真机测试。
