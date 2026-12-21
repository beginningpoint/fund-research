export type ResearchDataStatus = 'pending' | 'loading' | 'error' | 'insufficient' | 'missing_benchmark' | 'empty_holdings' | 'empty_announcements' | 'not_disclosed' | 'unsupported' | 'ready';
export function resolveResearchDataState(input: {
  loading?: boolean; error?: boolean; loaded?: boolean; supported?: boolean;
  insufficient?: boolean; missingBenchmark?: boolean; notDisclosed?: boolean; empty?: 'holdings' | 'announcements';
}): ResearchDataStatus {
  if (input.loading) return 'loading';
  if (input.error) return 'error';
  if (input.supported === false) return 'unsupported';
  if (!input.loaded) return 'pending';
  if (input.notDisclosed) return 'not_disclosed';
  if (input.insufficient) return 'insufficient';
  if (input.missingBenchmark) return 'missing_benchmark';
  if (input.empty === 'holdings') return 'empty_holdings';
  if (input.empty === 'announcements') return 'empty_announcements';
  return 'ready';
}
