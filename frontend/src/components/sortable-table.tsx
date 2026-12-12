import * as React from 'react';
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

interface SortableTableProps<TData> {
  data: TData[];
  columns: ColumnDef<TData>[];
  initialSorting?: SortingState;
  getRowClassName?: (row: TData) => string | undefined;
  onRowClick?: (row: TData) => void;
  renderSubRow?: (row: TData) => React.ReactNode;
  testId?: string;
}

export function SortableColumnHeader({
  label,
  align = 'left',
  isSorted,
  onToggle,
}: {
  label: string;
  align?: 'left' | 'right';
  isSorted: false | 'asc' | 'desc';
  onToggle: () => void;
}) {
  return (
    <Button
      variant="ghost"
      size="xs"
      onClick={onToggle}
      className={`-mx-2 h-7 px-2 font-medium ${align === 'right' ? 'ml-auto flex-row-reverse' : ''}`}
    >
      <span>{label}</span>
      {isSorted === 'asc' ? (
        <ArrowUp className="size-3" />
      ) : isSorted === 'desc' ? (
        <ArrowDown className="size-3" />
      ) : (
        <ArrowUpDown className="size-3 opacity-50" />
      )}
    </Button>
  );
}

export function SortableTable<TData>({
  data,
  columns,
  initialSorting = [],
  getRowClassName,
  onRowClick,
  renderSubRow,
  testId,
}: SortableTableProps<TData>) {
  const [sorting, setSorting] = React.useState<SortingState>(initialSorting);

  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="w-full overflow-x-auto" data-testid={testId}>
      <Table>
        <TableHeader>
          {table.getHeaderGroups().map((headerGroup) => (
            <TableRow key={headerGroup.id}>
              {headerGroup.headers.map((header) => (
                <TableHead key={header.id}>
                  {header.isPlaceholder
                    ? null
                    : flexRender(header.column.columnDef.header, header.getContext())}
                </TableHead>
              ))}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {table.getRowModel().rows.map((row) => {
            const subRow = renderSubRow ? renderSubRow(row.original) : null;
            return (
              <React.Fragment key={row.id}>
                <TableRow
                  className={
                    onRowClick
                      ? `cursor-pointer ${getRowClassName?.(row.original) ?? ''}`
                      : getRowClassName?.(row.original)
                  }
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                >
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
                {subRow ? (
                  <TableRow className="bg-muted/30 hover:bg-muted/30">
                    <TableCell colSpan={row.getVisibleCells().length} className="whitespace-normal">
                      {subRow}
                    </TableCell>
                  </TableRow>
                ) : null}
              </React.Fragment>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
