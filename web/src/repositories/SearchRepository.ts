import type { SearchResponse } from '../models/SearchResult'

async function search(
  query: string,
  options?: {
    project?: string
    version?: string
    includeHidden?: boolean
  }
): Promise<SearchResponse> {
  const params = new URLSearchParams()
  params.append('q', query)

  if (options?.project) {
    params.append('project', options.project)
  }
  if (options?.version) {
    params.append('version', options.version)
  }
  if (options?.includeHidden) {
    params.append('include_hidden', 'true')
  }

  const res = await fetch(`/api/search?${params.toString()}`)

  if (!res.ok) {
    console.error(`Search failed: ${res.status}`)
    return {
      query,
      total: 0,
      results: [],
    }
  }

  const json = (await res.json()) as SearchResponse
  return json
}

function getSearchResultUrl(result: { project: string; version: string; file_path: string }): string {
  return `/doc/${result.project}/${result.version}/${result.file_path}`
}

const exp = {
  search,
  getSearchResultUrl,
}

export default exp
