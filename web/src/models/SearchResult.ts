export interface SearchResult {
  project: string
  version: string
  file_path: string
  file_name: string
  score: number
  snippet: string
  hidden: boolean
}

export interface SearchResponse {
  query: string
  total: number
  results: SearchResult[]
}
