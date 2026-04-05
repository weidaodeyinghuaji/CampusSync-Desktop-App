# CampusSync PyQt Desktop

面向大学生的桌面端课表管理工具，基于 `PySide6 + SQLite`。

## 功能模块

- 学期/周次切换
- 课程新增、编辑、删除
- 课表冲突检测
- OCR 多引擎识别（本地 / 系统原生 / 云端）
- 本地数据持久化
- 课表导入/导出（CSV、iCal）
- DDL 提醒弹窗
- 主题切换（浅色/深色）
- 多语言支持（中/英）

## 快速启动

```bash
pip install -e .
python main.py
```

## 测试

```bash
pytest
```

## 打包

- Windows: `scripts/build_windows.ps1`
- macOS: `scripts/build_macos.sh`
- Linux: `scripts/build_linux.sh`
