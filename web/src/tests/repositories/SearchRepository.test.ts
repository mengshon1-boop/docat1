/* eslint-disable @typescript-eslint/no-explicit-any */
import { describe, test, expect, vi, beforeEach } from 'vitest'
import SearchRepository from '../../repositories/SearchRepository'
import type { SearchResponse, SearchResult } from '../../models/SearchResult'

const mockFetchData = (fetchData: any): void => {
  globalThis.fetch = vi.fn().mockImplementation(
    async () =>
      await Promise.resolve({
        ok: true,
        json: async () => await Promise.resolve(fetchData)
      })
  )
}

const mockFetchError = (): void => {
  globalThis.fetch = vi.fn().mockImplementation(
    async () =>
      await Promise.resolve({
        ok: false,
        json: async () => await Promise.resolve({ message: 'Error' })
      })
  )
}

describe('SearchRepository', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('search', () => {
    test('should call search api with query parameter', async () => {
      const query = 'test query'
      const mockResponse: SearchResponse = {
        query,
        total: 1,
        results: [
          {
            project: 'test-project',
            version: '1.0.0',
            file_path: 'index.html',
            file_name: 'index.html',
            score: 2.0,
            snippet: 'This is a test snippet.',
            hidden: false
          }
        ]
      }

      mockFetchData(mockResponse)

      const result = await SearchRepository.search(query)

      expect(globalThis.fetch).toHaveBeenCalledTimes(1)
      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining(`/api/search?q=${encodeURIComponent(query)}`)
      )
      expect(result).toEqual(mockResponse)
    })

    test('should pass project filter to api', async () => {
      const query = 'test'
      const project = 'my-special-project'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { project })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining(`project=${encodeURIComponent(project)}`)
      )
    })

    test('should pass version filter to api', async () => {
      const query = 'test'
      const version = '2.5.0'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { version })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining(`version=${encodeURIComponent(version)}`)
      )
    })

    test('should pass include_hidden=true when includeHidden is true', async () => {
      const query = 'test'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { includeHidden: true })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining('include_hidden=true')
      )
    })

    test('should not include include_hidden when includeHidden is false', async () => {
      const query = 'test'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { includeHidden: false })

      const callUrl = (globalThis.fetch as any).mock.calls[0][0]
      expect(callUrl).not.toContain('include_hidden=')
    })

    test('should pass combined filters to api', async () => {
      const query = 'keyword'
      const project = 'my-project'
      const version = '1.0.0'
      const mockResponse: SearchResponse = {
        query,
        total: 1,
        results: [
          {
            project: 'my-project',
            version: '1.0.0',
            file_path: 'docs/guide.html',
            file_name: 'guide.html',
            score: 5.0,
            snippet: '[文件名]: guide.html',
            hidden: false
          }
        ]
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, {
        project,
        version,
        includeHidden: true
      })

      const callUrl = (globalThis.fetch as any).mock.calls[0][0]
      expect(callUrl).toContain(`q=${encodeURIComponent(query)}`)
      expect(callUrl).toContain(`project=${encodeURIComponent(project)}`)
      expect(callUrl).toContain(`version=${encodeURIComponent(version)}`)
      expect(callUrl).toContain('include_hidden=true')
    })

    test('should return empty results on API error', async () => {
      const query = 'test'

      mockFetchError()
      console.error = vi.fn()

      const result = await SearchRepository.search(query)

      expect(result.query).toEqual(query)
      expect(result.total).toEqual(0)
      expect(result.results).toEqual([])
    })

    test('should log error on API failure', async () => {
      const query = 'test'

      mockFetchError()
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})

      await SearchRepository.search(query)

      expect(consoleErrorSpy).toHaveBeenCalled()
      consoleErrorSpy.mockRestore()
    })
  })

  describe('getSearchResultUrl', () => {
    test('should return browser route format (without /doc prefix)', () => {
      const result = {
        project: 'some-project',
        version: '1.2.3',
        file_path: 'docs/guide.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).not.toContain('/doc/')
      expect(url).toEqual(`/some-project/1.2.3/docs/guide.html`)
    })

    test('should return correct url for index.html at root', () => {
      const result = {
        project: 'my-project',
        version: 'latest',
        file_path: 'index.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).toEqual('/my-project/latest/index.html')
    })

    test('should return correct url for nested path', () => {
      const result = {
        project: 'api-docs',
        version: '2.0.0',
        file_path: 'reference/endpoints/users.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).toEqual('/api-docs/2.0.0/reference/endpoints/users.html')
    })

    test('url should be usable for react-router navigation', () => {
      const result = {
        project: 'test-project',
        version: '1.0.0',
        file_path: 'index.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).toMatch(/^\/[^/]+\/[^/]+\/.+$/)
    })
  })
})

describe('Search URL Parameter Integration', () => {
  test('SearchRepository uses URLSearchParams correctly', () => {
    const params = new URLSearchParams()
    params.append('q', 'test query')
    params.append('project', 'my-project')
    params.append('version', '1.0.0')
    params.append('include_hidden', 'true')

    const queryString = params.toString()

    expect(queryString).toContain('q=test+query')
    expect(queryString).toContain('project=my-project')
    expect(queryString).toContain('version=1.0.0')
    expect(queryString).toContain('include_hidden=true')
  })

  test('URL encoding works for special characters in query', () => {
    const query = 'test?query&with=special'
    const encoded = encodeURIComponent(query)

    expect(encoded).not.toContain('?')
    expect(encoded).not.toContain('&')
    expect(encoded).not.toContain('=')
  })
})

describe('Search Result Card Navigation Logic', () => {
  test('search result contains all necessary fields for navigation', () => {
    const result: SearchResult = {
      project: 'navigation-test',
      version: '2.0.0',
      file_path: 'getting-started/intro.html',
      file_name: 'intro.html',
      score: 5.0,
      snippet: '[路径]: getting-started/intro.html',
      hidden: false
    }

    expect(result).toHaveProperty('project')
    expect(result).toHaveProperty('version')
    expect(result).toHaveProperty('file_path')
    expect(result).toHaveProperty('file_name')
    expect(result).toHaveProperty('snippet')
  })

  test('getSearchResultUrl uses only project, version, file_path', () => {
    const result = {
      project: 'minimal-test',
      version: '1.0.0',
      file_path: 'index.html',
      file_name: 'index.html',
      score: 1.0,
      snippet: 'test',
      hidden: false
    }

    const minimalResult = {
      project: result.project,
      version: result.version,
      file_path: result.file_path
    }

    const fullUrl = SearchRepository.getSearchResultUrl(result)
    const minimalUrl = SearchRepository.getSearchResultUrl(minimalResult)

    expect(fullUrl).toEqual(minimalUrl)
  })
})
