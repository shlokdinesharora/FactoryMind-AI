import type { DocumentItem } from './knowledge-base.service';

export type DocumentSort = 'name' | 'pages' | 'type' | 'date';
export type SortOrder = 'ascending' | 'descending';

export function sortDocuments(documents: DocumentItem[], sortBy: DocumentSort, order: SortOrder): DocumentItem[] {
  const nameCompare = (a: DocumentItem, b: DocumentItem) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' });
  const value = (doc: DocumentItem): string | number | null => {
    if (sortBy === 'pages') return doc.pages;
    if (sortBy === 'date') return doc.added_at;
    if (sortBy === 'type') {
      const dot = doc.name.lastIndexOf('.');
      return dot > 0 && dot < doc.name.length - 1 ? doc.name.slice(dot + 1).toLowerCase() : null;
    }
    return doc.name;
  };
  return [...documents].sort((a, b) => {
    const left = value(a), right = value(b);
    const direction = order === 'ascending' ? 1 : -1;
    if (left === null || right === null) {
      if (left === right) return nameCompare(a, b) * direction;
      return left === null ? 1 : -1;
    }
    const comparison = typeof left === 'number' && typeof right === 'number'
      ? left - right
      : String(left).localeCompare(String(right), undefined, { numeric: true, sensitivity: 'base' });
    return (comparison || nameCompare(a, b)) * direction;
  });
}
