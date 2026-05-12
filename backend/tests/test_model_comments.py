from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


def test_all_model_tables_and_columns_have_comments() -> None:
    """Ensure ORM tables and columns always carry database comments."""
    apply_model_comments(Base.metadata)

    missing_table_comments = [table.name for table in Base.metadata.tables.values() if not table.comment]
    missing_column_comments = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.tables.values()
        for column in table.columns
        if not column.comment
    ]

    assert missing_table_comments == []
    assert missing_column_comments == []
