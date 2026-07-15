import { useMemo } from "react";
import { Table, type TableColumnsType, type TableProps } from "antd";
import "@/styles/common.css";

type DataTableColumn<RecordType extends object> =
  TableColumnsType<RecordType>[number];
type DataTableColumnGroup<RecordType extends object> =
  DataTableColumn<RecordType> & {
    children: TableColumnsType<RecordType>;
  };

function hasChildColumns<RecordType extends object>(
  column: DataTableColumn<RecordType>
): column is DataTableColumnGroup<RecordType> {
  return (
    "children" in column &&
    Array.isArray((column as { children?: unknown }).children)
  );
}

function getColumnIdentifier<RecordType extends object>(
  column: DataTableColumn<RecordType>
) {
  const key = column.key === undefined ? "" : String(column.key);
  const dataIndex =
    "dataIndex" in column
      ? Array.isArray(column.dataIndex)
        ? column.dataIndex.join(".")
        : column.dataIndex === undefined
        ? ""
        : String(column.dataIndex)
      : "";
  const title = typeof column.title === "string" ? column.title : "";
  return { dataIndex, key, title };
}

function isActionColumn<RecordType extends object>(
  column: DataTableColumn<RecordType>
) {
  const { dataIndex, key, title } = getColumnIdentifier(column);
  return (
    title === "操作" ||
    key === "actions" ||
    key === "action" ||
    dataIndex === "actions"
  );
}

function collectLeafColumns<RecordType extends object>(
  columns: TableColumnsType<RecordType>,
  leafColumns: DataTableColumn<RecordType>[] = []
) {
  columns.forEach((column) => {
    if (hasChildColumns(column)) {
      collectLeafColumns(column.children, leafColumns);
      return;
    }
    leafColumns.push(column);
  });
  return leafColumns;
}

function resolveColumns<RecordType extends object>(
  columns?: TableColumnsType<RecordType>
): TableColumnsType<RecordType> | undefined {
  if (!columns) {
    return columns;
  }

  const leafColumns = collectLeafColumns(columns);
  if (leafColumns.some((column) => column.fixed !== undefined)) {
    return columns;
  }

  let leftFixedCount = 0;
  const defaultLeftColumns = new Set<DataTableColumn<RecordType>>();
  const defaultActionColumns = new Set<DataTableColumn<RecordType>>();

  leafColumns.forEach((column) => {
    if (isActionColumn(column) && column.fixed === undefined) {
      defaultActionColumns.add(column);
    }
  });

  for (const column of leafColumns) {
    if (leftFixedCount >= 2) {
      break;
    }
    if (isActionColumn(column) || column.fixed !== undefined) {
      continue;
    }
    defaultLeftColumns.add(column);
    leftFixedCount += 1;
  }

  if (defaultLeftColumns.size === 0 && defaultActionColumns.size === 0) {
    return columns;
  }

  return columns.map((column) => {
    if (hasChildColumns(column)) {
      return {
        ...column,
        children: resolveColumns(column.children),
      };
    }
    if (defaultActionColumns.has(column)) {
      return { ...column, fixed: "right" };
    }
    if (defaultLeftColumns.has(column)) {
      return { ...column, fixed: "left" };
    }
    return column;
  });
}

function resolveClassName(className?: string) {
  const classNames = new Set((className ?? "").split(/\s+/).filter(Boolean));
  classNames.add("prototype-ant-table");
  return Array.from(classNames).join(" ");
}

/**
 * Render the project-standard Ant Design table with nowrap cells, horizontal overflow, and default fixed action/leading columns.
 */
function DataTable<RecordType extends object = object>({
  className,
  columns,
  scroll,
  ...props
}: TableProps<RecordType>) {
  const resolvedColumns = useMemo(() => resolveColumns(columns), [columns]);
  const resolvedScroll =
    scroll?.x === undefined ? { ...scroll, x: "max-content" } : scroll;
  const resolvedRowSelection = props.rowSelection
    ? {
        preserveSelectedRowKeys: true,
        ...props.rowSelection,
      }
    : undefined;
  const resolvedPagination =
    props.pagination === false
      ? false
      : {
          size: "small" as const,
          showTotal: (total: number) => `共 ${total} 条`,
          ...props.pagination,
        };

  return (
    <Table<RecordType>
      {...props}
      className={resolveClassName(className)}
      columns={resolvedColumns}
      pagination={resolvedPagination}
      rowSelection={resolvedRowSelection}
      scroll={resolvedScroll}
    />
  );
}

export default DataTable;
