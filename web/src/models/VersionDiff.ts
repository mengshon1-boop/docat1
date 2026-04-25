export interface FileInfo {
  path: string
  name: string
  size: number
  is_binary: boolean
  last_modified: Date
}

export interface FileListResponse {
  files: FileInfo[]
}

export interface DiffSegment {
  type: 'equal' | 'insert' | 'delete'
  content: string
  line_number_old: number | null
  line_number_new: number | null
}

export interface TextFileDiff {
  path: string
  segments: DiffSegment[]
  added_lines: number
  removed_lines: number
}

export interface BinaryFileDiff {
  path: string
  size_old: number
  size_new: number
  size_change: number
  last_modified_old: Date
  last_modified_new: Date
}

export interface FileDiff {
  path: string
  type: 'text' | 'binary'
  text_diff?: TextFileDiff
  binary_diff?: BinaryFileDiff
}

export interface CompareResponse {
  version_old: string
  version_new: string
  files_added: string[]
  files_removed: string[]
  files_modified: FileDiff[]
  files_unchanged: string[]
}

export interface FileContentResponse {
  type: 'text' | 'binary'
  path: string
  content?: string[]
  size?: number
  last_modified?: number
}
