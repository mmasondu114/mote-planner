# Mote Planner · Tahoe 风格日历

Windows 上双击 `dist\LiquidGlass\MotePlanner.exe` 打开新版。原打包版 `dist\MotePlanner.exe` 仍保留。开发环境沿用项目根目录的 `launch_mote.bat` 或 `launch_mote.ps1`，两者都会使用项目的 Python 虚拟环境。

[观看 16 秒操作预览](interactions.mp4)　[小窗口](compact.png)　[任务弹窗](event.png)　[日视图](day.png)　[月视图](month.png)　[年视图](year.png)　[对话与排期](chat.png)　[伙伴模式](companion.png)

![Mote 周视图。左侧按类别筛选，右侧按时间排列任务](week.png)

## 数据在哪里

| 启动方式 | 默认数据库 |
| --- | --- |
| 新旧两个 Windows EXE | `%LOCALAPPDATA%\MotePlanner\mote_planner.db` |
| 源码启动脚本 | 项目目录下的 `backend\data\mote_planner.db` |

两个入口都优先使用已设置的 `MOTE_DB_PATH`。新版沿用原项目的数据规则，打开不同入口时可能看到不同的任务。仅想尝试界面时可指定一份新的数据库文件。演示任务只出现在预览中。

## 日历操作

- 在顶部点选或横向拖动日、周、月、年切换器。点左上角的侧栏图标可收起分类和小月历。右上角的分栏按钮开关详情区。窄窗把撤销、Agent 和设置收进「更多」。
- 日、周视图中，双击空白时段可新建任务。按住空白处拖选时段，会把起止时间带入表单。将「待定」任务拖入时间格可以安排时段。
- 单击任务看详情，双击编辑，右键打开操作菜单。拖动任务改期，拖动底边调整时长。时间以 15 分钟为步长。Esc 可取消拖动。锁定或已完成的任务不能直接拖动。
- 月视图中，拖动有时间的任务会保留时刻，拖动只有截止时间的待办会修改截止日期。双击日期数字进入日视图，双击日期下的空白处添加待办。
- 年视图中，点击月份标题看整月，点击日期看当天。单击左侧某个类别可切换显示，按住 Ctrl 单击可批量选中或取消。
- 在标准模式，点侧栏的专注时钟打开概览，用播放按钮开始或暂停。日历和对话共用同一个计时器。对话页的快速录入方案可以先逐项核对，再应用或放弃。伙伴形象沿用项目原有的接入验证规则。

## 快捷键

| 操作 | Windows |
| --- | --- |
| 日历、对话 | Ctrl+1、Ctrl+2 |
| 日、周、月、年、时间表 | Alt+1 至 Alt+5 |
| 回到今天、前往日期 | Ctrl+T、Ctrl+Shift+T |
| 前后翻页 | Ctrl+←、Ctrl+→ |
| 新建任务、快速录入 | Ctrl+N、Ctrl+Shift+N |
| 搜索标题和备注 | Ctrl+F，按 ↑ 或 ↓ 选取，Enter 定位 |
| 在日、周视图中缩放时间轴、前后翻页 | Ctrl+滚轮、Shift+滚轮 |
| 撤销最近一次可撤销的排期 | Ctrl+Z，输入框内优先撤销文字编辑 |
| 打开设置 | Ctrl+, |

## 设计与运行环境

以 [macOS Tahoe 日历](https://support.apple.com/guide/calendar/welcome/16.0/mac/26) 的浅色日、周视图为尺寸参照。814 × 522 为最小逻辑窗口，侧栏宽 190，内缩 8，工具栏按钮高 32，周视图每小时高 42。大屏默认打开至 1380 × 880，按工作区大小和系统缩放调整。这里的单位均为 Qt 逻辑像素。

沿用 PySide6 6.8.1.1 和 Qt Widgets。参照 [Apple 的 Liquid Glass 演示](https://developer.apple.com/videos/play/wwdc2025/219/)，玻璃面板对本窗口内的内容做模糊、边缘折射和高光合成。系统字体、原生窗口行为及动画曲线在 Windows 和 macOS 上有差异。程序不会为玻璃背景截取桌面或其他应用。

程序启动时读取 Windows 的动画和透明度偏好。还可在启动前单独设置 `MOTE_REDUCE_MOTION=1` 或 `MOTE_REDUCE_TRANSPARENCY=1`。

预览使用独立的演示数据和指定日期。视频由 Qt 测试输入驱动窗口录制，叠加了指针，采用 30 帧每秒输出。伙伴页用模拟的已连接状态展示项目自带形象。真实外部模型和麦克风未参与演示。

## 开发验证

在项目根目录使用已有虚拟环境和 PyInstaller 配置。以下构建路径保留原来的 `dist\MotePlanner.exe`。

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests desktop/tests -q
.\.venv\Scripts\python.exe -m PyInstaller --distpath dist\LiquidGlass --workpath build\LiquidGlass MotePlanner.spec
```

日历布局和手势由 [test_calendar_ui.py](../../desktop/tests/test_calendar_ui.py) 覆盖。对话方案、入库和撤销见 [test_workflows.py](../../desktop/tests/test_workflows.py)。
