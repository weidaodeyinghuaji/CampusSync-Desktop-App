from dataclasses import dataclass


@dataclass
class I18N:
    language: str = "zh"

    TEXT = {
        "zh": {
            "home": "首页",
            "import": "导入课表",
            "calendar": "课程日历",
            "ddl": "DDL管理",
            "settings": "设置",
            "import_success": "导入成功",
            "export_success": "导出成功",
            "save": "保存",
            "cancel": "取消",
            
            # Task Enums
            "task_all": "全部",
            "task_homework": "作业",
            "task_exam": "考试",
            "task_activity": "活动",
            "task_low": "低",
            "task_medium": "中",
            "task_high": "高",
            "task_pending": "进行中",
            "task_completed": "已完成",
            "task_expired": "已过期",
            "task_deadline": "按截止时间",
            "task_created_at": "按创建时间",
            "task_priority": "按优先级",
        },
        "en": {
            "home": "Home",
            "import": "Import",
            "calendar": "Calendar",
            "ddl": "Tasks",
            "settings": "Settings",
            "import_success": "Imported successfully",
            "export_success": "Exported successfully",
            "save": "Save",
            "cancel": "Cancel",
            
            # Task Enums
            "task_all": "All",
            "task_homework": "Homework",
            "task_exam": "Exam",
            "task_activity": "Activity",
            "task_low": "Low",
            "task_medium": "Medium",
            "task_high": "High",
            "task_pending": "Pending",
            "task_completed": "Completed",
            "task_expired": "Expired",
            "task_deadline": "By Deadline",
            "task_created_at": "By Creation",
            "task_priority": "By Priority",
        },
    }

    def t(self, key: str) -> str:
        return self.TEXT.get(self.language, self.TEXT["zh"]).get(key, key)
