from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy.orm import sessionmaker

from app.models.base import Base, engine
from app.services import business_report_export


def _db_session():
    """Create one isolated session for export tests."""
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def test_business_report_export_builds_dynamic_header(monkeypatch) -> None:
    """Ensure the exported workbook contains dynamic columns and final total row."""
    db = _db_session()

    report = {
        "month": "2026-06",
        "summary": {
            "studentCount": 3,
            "teacherCount": 2,
            "performanceAmount": 180000.0,
            "refundAmount": -5000.0,
            "afterRefundAmount": 175000.0,
            "targetAmount": 100000.0,
            "completionRate": 175.0,
        },
        "productSummaries": [
            {"key": "intermediateCount", "label": "中级", "color": "blue", "total": 2},
            {"key": "seniorCount", "label": "高级", "color": "geekblue", "total": 1},
            {"key": "electricianCount", "label": "电工", "color": "cyan", "total": 0},
        ],
        "groups": [
            {
                "department": "市场部",
                "groupName": "一组",
                "teachers": [
                    {
                        "teacherName": "张三",
                        "workTypeCounts": [{"name": "intermediateCount", "total": 2}],
                        "venueAmount": 0.0,
                        "studentCount": 1,
                        "performanceAmount": 60000.0,
                        "refundAmount": 0.0,
                        "afterRefundAmount": 60000.0,
                        "targetAmount": 50000.0,
                    }
                ],
            },
            {
                "department": "教务部",
                "groupName": "二组",
                "teachers": [
                    {
                        "teacherName": "李四",
                        "workTypeCounts": [{"name": "seniorCount", "total": 1}],
                        "venueAmount": 0.0,
                        "studentCount": 1,
                        "performanceAmount": 120000.0,
                        "refundAmount": -5000.0,
                        "afterRefundAmount": 115000.0,
                        "targetAmount": 0.0,
                    }
                ],
            },
        ],
        "filterOptions": {"departments": ["市场部", "教务部"], "groups": ["一组", "二组"]},
        "lastSyncedAt": "2026-06-16T00:00:00+08:00",
    }

    work_type_settings = {
        "selectedNames": ["中级消防设施操作员", "高级消防设施操作员", "电工"],
    }

    monkeypatch.setattr(business_report_export, "get_business_enrollment_report", lambda *args, **kwargs: report)
    monkeypatch.setattr(business_report_export, "get_business_report_work_type_settings", lambda db: work_type_settings)

    content = business_report_export.export_business_enrollment_report(db, 2026, 6, selected_names=["中级消防设施操作员", "高级消防设施操作员", "电工"])
    workbook = load_workbook(BytesIO(content))
    worksheet = workbook[workbook.sheetnames[0]]

    assert worksheet.cell(2, 1).value == "团队"
    assert worksheet.cell(2, 3).value == "招生老师"
    assert worksheet.cell(2, 4).value == "中级消防设施操作员"
    assert worksheet.cell(2, 5).value == "高级消防设施操作员"
    assert worksheet.cell(2, 6).value == "电工"
    assert worksheet.cell(worksheet.max_row, 1).value == "学校招生总计"
