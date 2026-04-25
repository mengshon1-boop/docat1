import semver from 'semver'
import type ProjectDetails from '../models/ProjectDetails'
import type { CompareResponse, FileContentResponse, FileListResponse } from '../models/VersionDiff'
import { type Project } from '../models/ProjectsResponse'

export enum ProjectErrorType {
  ProjectNotFound = 'ProjectNotFound',
  NetworkError = 'NetworkError',
  EmptyVersions = 'EmptyVersions',
  VersionNotFound = 'VersionNotFound'
}

export enum UploadErrorType {
  CorruptedZip = 'corrupted_zip',
  EmptyZip = 'empty_zip',
  InvalidPath = 'invalid_path',
  FileTooLarge = 'file_too_large',
  UnsupportedType = 'unsupported_type',
  NoIndexHtml = 'no_index_html',
  ExtractionFailed = 'extraction_failed',
  ServerError = 'server_error'
}

export class ProjectError extends Error {
  type: ProjectErrorType
  details?: string

  constructor(type: ProjectErrorType, message: string, details?: string) {
    super(message)
    this.type = type
    this.details = details
    this.name = 'ProjectError'
  }
}

const RESOURCE = 'doc'

export function parseDate(value: unknown): Date | null {
  if (value == null) {
    return null
  }

  if (value instanceof Date) {
    return value
  }

  if (typeof value === 'number') {
    if (Number.isNaN(value) || !Number.isFinite(value)) {
      return null
    }

    const isLikelySeconds = value <= 9999999999

    if (isLikelySeconds) {
      const dateFromSeconds = new Date(value * 1000)
      if (!Number.isNaN(dateFromSeconds.getTime())) {
        return dateFromSeconds
      }
    }

    const dateFromMs = new Date(value)
    if (!Number.isNaN(dateFromMs.getTime())) {
      return dateFromMs
    }

    return null
  }

  if (typeof value === 'string') {
    if (value === '') {
      return null
    }

    const numberValue = Number(value)
    if (!Number.isNaN(numberValue)) {
      return parseDate(numberValue)
    }

    const date = new Date(value)
    if (!Number.isNaN(date.getTime())) {
      return date
    }
    return null
  }

  return null
}

function dateTimeReviver(key: string, value: unknown) {
  if (key === 'timestamp') {
    const date = parseDate(value)
    return date ?? value
  }
  return value
}

function filterHiddenVersions(allProjects: Project[]): Project[] {
  // create deep-copy first
  const projects = JSON.parse(JSON.stringify(allProjects), dateTimeReviver) as Project[]

  projects.forEach((p) => {
    p.versions = p.versions.filter((v) => !v.hidden)
  })

  return projects.filter((p) => p.versions.length > 0)
}

/**
 * Returns a list of all versions of a project.
 * @param {string} projectName Name of the project
 * @throws {ProjectError} When project is not found, network error occurs, or versions list is empty
 */
async function getVersions(projectName: string): Promise<ProjectDetails[]> {
  let res: Response
  try {
    res = await fetch(`/api/projects/${projectName}?include_hidden=true`)
  } catch (e) {
    const errorMsg = e instanceof Error ? e.message : 'Unknown network error'
    throw new ProjectError(
      ProjectErrorType.NetworkError,
      'Failed to fetch project versions',
      errorMsg
    )
  }

  if (!res.ok) {
    if (res.status === 404) {
      throw new ProjectError(
        ProjectErrorType.ProjectNotFound,
        `Project '${projectName}' does not exist`,
        `Status: ${res.status}`
      )
    }

    let errorMessage = 'Unknown error'
    try {
      const json = (await res.json()) as { message: string }
      errorMessage = json.message
    } catch {
      // Ignore JSON parse error
    }

    throw new ProjectError(
      ProjectErrorType.NetworkError,
      `Failed to fetch project versions: ${res.status}`,
      errorMessage
    )
  }

  const json = (await res.json()) as {
    versions: ProjectDetails[]
  }

  return json.versions
}

/**
 * Returns the latest version of a project.
 * Order of precedence: latest, latest tag, latest version
 * @param versions all versions of a project
 */
function getLatestVersion(versions: ProjectDetails[]): ProjectDetails {
  const latest = versions.find((v) => v.name.includes('latest'))
  if (latest != null) {
    return latest
  }

  const latestTag = versions.find((v) => v.tags.includes('latest'))
  if (latestTag != null) {
    return latestTag
  }

  const sortedVersions = versions.sort((a, b) => compareVersions(a, b))

  return sortedVersions[sortedVersions.length - 1]
}

/**
 * Returns the logo URL of a given project
 * @param {string} projectName Name of the project
 */
function getProjectLogoURL(projectName: string): string {
  return `/${RESOURCE}/${projectName}/logo`
}

/**
 * Returns the project documentation URL
 * @param {string} projectName Name of the project
 * @param {string} version Version name
 * @param {string?} docsPath Path to the documentation page
 * @param {string?} hash Hash part of the url (html id)
 */
function getProjectDocsURL(
  projectName: string,
  version: string,
  docsPath?: string,
  hash?: string
): string {
  return `/${RESOURCE}/${projectName}/${version}/${docsPath ?? ''}${hash ?? ''}`
}

export interface UploadResult {
  success: boolean
  message: string
  errorType?: UploadErrorType
  details?: string
  isWarning?: boolean
}

interface UploadResponse {
  success: boolean
  message: string
  error_type?: string
  details?: string
}

function getUploadErrorMessage(errorType: string | undefined, message: string, details?: string): string {
  let userMessage = message

  switch (errorType) {
    case UploadErrorType.CorruptedZip:
      userMessage = 'The zip file appears to be corrupted. Please try creating a new zip file and upload again.'
      break
    case UploadErrorType.EmptyZip:
      userMessage = 'The zip file is empty. Please ensure your zip file contains at least one document file (like index.html).'
      break
    case UploadErrorType.InvalidPath:
      userMessage = 'The zip file contains invalid file paths. Please check for paths containing ".." or absolute paths.'
      break
    case UploadErrorType.FileTooLarge:
      userMessage = 'The zip file or one of its files exceeds the maximum allowed size.'
      break
    case UploadErrorType.UnsupportedType:
      userMessage = 'The zip file contains unsupported file types.'
      break
    case UploadErrorType.NoIndexHtml:
      userMessage = message
      break
    case UploadErrorType.ExtractionFailed:
      userMessage = 'Failed to extract the zip file. The file may be corrupted or in an unsupported format.'
      break
    case UploadErrorType.ServerError:
      userMessage = 'A server error occurred during upload. Please try again later.'
      break
    default:
      userMessage = message
  }

  if (details) {
    return `${userMessage}\n\nDetails: ${details}`
  }

  return userMessage
}

/**
 * Uploads new project documentation
 * @param {string} projectName Name of the project
 * @param {string} version Name of the version
 * @param {FormData} body Data to upload
 * @returns {Promise<UploadResult>} Success status, message, and optional error details
 */
async function upload(
  projectName: string,
  version: string,
  body: FormData
): Promise<UploadResult> {
  try {
    const resp = await fetch(`/api/${projectName}/${version}`, {
      method: 'POST',
      body
    })

    let responseJson: UploadResponse | undefined
    try {
      responseJson = (await resp.json()) as UploadResponse
    } catch {
      // JSON parse error handling below
    }

    if (resp.ok) {
      const json = responseJson || { success: true, message: 'Upload successful' }
      const msg = json.message
      
      if (json.error_type === UploadErrorType.NoIndexHtml) {
        return {
          success: true,
          message: getUploadErrorMessage(json.error_type, msg, json.details),
          errorType: json.error_type as UploadErrorType,
          details: json.details,
          isWarning: true
        }
      }

      return { success: true, message: msg }
    }

    const json = responseJson || { success: false, message: 'Upload failed' }
    
    switch (resp.status) {
      case 401:
        return {
          success: false,
          message: 'Authentication required. Please provide a valid token or log in.',
          errorType: json.error_type as UploadErrorType
        }
      case 403:
        return {
          success: false,
          message: json.message || 'You do not have permission to perform this action.',
          errorType: json.error_type as UploadErrorType
        }
      case 404:
        return {
          success: false,
          message: 'The requested resource was not found.',
          errorType: json.error_type as UploadErrorType
        }
      case 409:
        return {
          success: false,
          message: json.message || 'Conflict: the version or tag already exists.',
          errorType: json.error_type as UploadErrorType
        }
      case 504:
        return {
          success: false,
          message: 'Server unreachable. Please try again later.',
          errorType: UploadErrorType.ServerError
        }
      default:
        return {
          success: false,
          message: getUploadErrorMessage(json.error_type, json.message, json.details),
          errorType: json.error_type as UploadErrorType,
          details: json.details
        }
    }
  } catch (e) {
    return {
      success: false,
      message: `Network error: ${(e as Error).message || 'Unknown error occurred'}`,
      errorType: UploadErrorType.ServerError
    }
  }
}

/**
 * Claim the project token
 * @param {string} projectName Name of the project
 */
async function claim(projectName: string): Promise<{ token: string }> {
  const resp = await fetch(`/api/${projectName}/claim`)

  if (resp.ok) {
    const json = (await resp.json()) as { token: string }
    return json
  }

  switch (resp.status) {
    case 504:
      throw new Error('Failed to claim project: Server unreachable')
    default:
      throw new Error(
        `Failed to claim project: ${((await resp.json()) as { message: string }).message}`
      )
  }
}

/**
 * Deletes existing project documentation
 * @param {string} projectName Name of the project
 * @param {string} version Name of the version
 * @param {string} token Token to authenticate
 */
async function deleteDoc(
  projectName: string,
  version: string,
  token: string
): Promise<void> {
  const headers = { 'Docat-Api-Key': token }
  const resp = await fetch(`/api/${projectName}/${version}`, {
    method: 'DELETE',
    headers
  })

  if (resp.ok) return

  switch (resp.status) {
    case 401:
      throw new Error('Failed to delete documentation: Invalid token')
    case 504:
      throw new Error('Failed to delete documentation: Server unreachable')
    default:
      throw new Error(
        `Failed to delete documentation: ${((await resp.json()) as { message: string }).message}`
      )
  }
}

/**
 * Check if a version is considered a "latest" version
 * A version is latest if:
 * 1. Its name is exactly "latest"
 * 2. Or it has a "latest" tag
 * 
 * @param version The version to check
 * @returns True if it's a latest version, false otherwise
 */
function isLatestVersion(version: { name: string; tags?: string[] }): boolean {
  return version.name === 'latest' || (version.tags ?? []).includes('latest')
}

/**
 * Compare two versions according to semantic version (semver library)
 * Order of precedence:
 * 1. "latest" versions (name is "latest" or has "latest" tag) come first
 * 2. Semantic versions sorted in descending order (newest first)
 * 3. Non-semantic versions sorted by string comparison
 *
 * @param {Object} versionA first version to compare
 * @param {string} versionA.name version name
 * @param {string[] | undefined} versionA.tags optional tags for this vertion
 *
 * @param {Object} versionB second version to compare
 * @param {string} versionB.name version name
 * @param {string[] | undefined} versionB.tags optional tags for this vertion
 */
function compareVersions(
  versionA: { name: string; tags?: string[] },
  versionB: { name: string; tags?: string[] }
): number {
  const isALatest = isLatestVersion(versionA)
  const isBLatest = isLatestVersion(versionB)

  if (isALatest && isBLatest) {
    return 0
  }

  if (isALatest) {
    return -1
  }

  if (isBLatest) {
    return 1
  }

  const semverA = semver.coerce(versionA.name)
  const semverB = semver.coerce(versionB.name)

  if (semverA == null && semverB == null) {
    return versionA.name.localeCompare(versionB.name)
  }

  if (semverA == null) {
    return 1
  }

  if (semverB == null) {
    return -1
  }

  const comparison = semver.compare(semverA, semverB)
  return comparison === 0 ? 0 : -comparison
}

/**
 * Returns boolean indicating if the project name is part of the favorites.
 * @param {string} projectName name of the project
 * @returns {boolean} - true is project is favorite
 */
function isFavorite(projectName: string): boolean {
  return localStorage.getItem(projectName) === 'favorite'
}

/**
 * Sets favorite preference on project
 * @param {string} projectName
 * @param {boolean} shouldBeFavorite
 */
function setFavorite(projectName: string, shouldBeFavorite: boolean): void {
  if (shouldBeFavorite) {
    localStorage.setItem(projectName, 'favorite')
  } else {
    localStorage.removeItem(projectName)
  }
}

/**
 * Get a list of all files in a specific version of a project.
 * @param projectName Name of the project
 * @param version Version name
 * @returns File list response
 */
async function getVersionFiles(projectName: string, version: string): Promise<FileListResponse> {
  let res: Response
  try {
    res = await fetch(`/api/${projectName}/${version}/files`)
  } catch (e) {
    const errorMsg = e instanceof Error ? e.message : 'Unknown network error'
    throw new ProjectError(
      ProjectErrorType.NetworkError,
      'Failed to fetch version files',
      errorMsg
    )
  }

  if (!res.ok) {
    let errorMessage = 'Unknown error'
    try {
      const json = (await res.json()) as { message: string }
      errorMessage = json.message
    } catch {
      // Ignore JSON parse error
    }

    if (res.status === 404) {
      throw new ProjectError(
        ProjectErrorType.VersionNotFound,
        'Version not found',
        errorMessage
      )
    }

    throw new ProjectError(
      ProjectErrorType.NetworkError,
      `Failed to fetch version files: ${res.status}`,
      errorMessage
    )
  }

  const json = (await res.json()) as FileListResponse

  json.files = json.files.map((file) => {
    const parsedDate = parseDate(file.last_modified)
    return {
      ...file,
      last_modified: parsedDate ?? new Date()
    }
  })

  return json
}

/**
 * Compare two versions of a project.
 * @param projectName Name of the project
 * @param versionOld Old version name
 * @param versionNew New version name
 * @returns Compare response
 */
async function compareProjectVersions(projectName: string, versionOld: string, versionNew: string): Promise<CompareResponse> {
  let res: Response
  try {
    res = await fetch(`/api/${projectName}/compare/${versionOld}/${versionNew}`)
  } catch (e) {
    const errorMsg = e instanceof Error ? e.message : 'Unknown network error'
    throw new ProjectError(
      ProjectErrorType.NetworkError,
      'Failed to compare versions',
      errorMsg
    )
  }

  if (!res.ok) {
    let errorMessage = 'Unknown error'
    try {
      const json = (await res.json()) as { message: string }
      errorMessage = json.message
    } catch {
      // Ignore JSON parse error
    }

    throw new ProjectError(
      ProjectErrorType.NetworkError,
      `Failed to compare versions: ${res.status}`,
      errorMessage
    )
  }

  const json = (await res.json()) as CompareResponse

  json.files_modified = json.files_modified.map((fileDiff) => {
    if (fileDiff.type === 'binary' && fileDiff.binary_diff) {
      const parsedOld = parseDate(fileDiff.binary_diff.last_modified_old)
      const parsedNew = parseDate(fileDiff.binary_diff.last_modified_new)
      return {
        ...fileDiff,
        binary_diff: {
          ...fileDiff.binary_diff,
          last_modified_old: parsedOld ?? new Date(),
          last_modified_new: parsedNew ?? new Date()
        }
      }
    }
    return fileDiff
  })

  return json
}

/**
 * Get the content of a specific file in a version.
 * @param projectName Name of the project
 * @param version Version name
 * @param filePath Path to the file
 * @returns File content response
 */
async function getFileContent(projectName: string, version: string, filePath: string): Promise<FileContentResponse> {
  let res: Response
  try {
    res = await fetch(`/api/${projectName}/${version}/file/${filePath}`)
  } catch (e) {
    const errorMsg = e instanceof Error ? e.message : 'Unknown network error'
    throw new ProjectError(
      ProjectErrorType.NetworkError,
      'Failed to fetch file content',
      errorMsg
    )
  }

  if (!res.ok) {
    let errorMessage = 'Unknown error'
    try {
      const json = (await res.json()) as { message: string }
      errorMessage = json.message
    } catch {
      // Ignore JSON parse error
    }

    throw new ProjectError(
      ProjectErrorType.NetworkError,
      `Failed to fetch file content: ${res.status}`,
      errorMessage
    )
  }

  return (await res.json()) as FileContentResponse
}

const exp = {
  getVersions,
  getLatestVersion,
  filterHiddenVersions,
  getProjectLogoURL,
  getProjectDocsURL,
  upload,
  claim,
  deleteDoc,
  compareVersions,
  isFavorite,
  setFavorite,
  getVersionFiles,
  compareProjectVersions,
  getFileContent,
  parseDate
}

export default exp
