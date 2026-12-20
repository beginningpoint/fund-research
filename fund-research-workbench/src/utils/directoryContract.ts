import type { DirectoryCapabilities, DirectoryPage } from '../services/directories';
import type { DirectoryKind } from './directoryFilters';

export function readDirectoryCapabilities(data: any, kind: DirectoryKind): DirectoryCapabilities {
  if (!data?.paths || typeof data.paths !== 'object') throw new Error('数据服务未返回有效的 OpenAPI 文档');
  const resolve = (p: any): any => p?.$ref ? p.$ref.replace(/^#\//, '').split('/').reduce((x: any, key: string) => x?.[key], data) : p;
  const get = (path: string) => data.paths[path]?.get || data.paths[`/api/v1${path}`]?.get;
  const operation = get(`/${kind}`);
  const parameters = (Array.isArray(operation?.parameters) ? operation.parameters : []).map(resolve).filter((p: any) => p?.in === 'query');
  const sorts = resolve(parameters.find((p: any) => p.name === 'sort_by')?.schema)?.enum;
  const related = kind === 'companies' ? 'company_id' : 'manager_id';
  const fundParameters = get('/funds')?.parameters;
  const fundDrilldown = (Array.isArray(fundParameters) ? fundParameters : []).map(resolve).some((p: any) => p?.in === 'query' && p?.name === related);
  return { available: !!operation, parameters: new Set<string>(parameters.map((p: any) => p.name).filter((name: unknown) => typeof name === 'string')),
    sorts: Array.isArray(sorts) ? sorts.filter((v): v is string => typeof v === 'string') : [], fundDrilldown };
}
export function validateDirectoryPage(page: DirectoryPage, kind: DirectoryKind, requestedPage: number, requestedSize: number): DirectoryPage {
  const id = kind === 'companies' ? 'company_id' : 'manager_id';
  if (!page || !Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0 || page.page !== requestedPage || page.page_size !== requestedSize
    || page.items.length > page.page_size || page.items.length > page.total
    || page.items.some((row) => typeof row?.[id] !== 'string' || !row[id]?.trim() || typeof row.name !== 'string' || !row.name.trim())
    || new Set(page.items.map((row) => row[id])).size !== page.items.length) throw new Error('列表响应缺少稳定标识或分页信息不一致，请核对接口');
  return page;
}
