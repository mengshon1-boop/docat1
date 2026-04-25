/* eslint-disable @typescript-eslint/no-explicit-any */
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
  describe('search', () => {
    test('should call search api with query', async () => {
      const query = 'test query'
      const mockResults: SearchResult[] = [
        {
          project: 'test-project',
          version: '1.0.0',
          file_path: 'index.html',
          file_name: 'index.html',
          score: 2.0,
          snippet: 'This is a test snippet with the query.',
          hidden: false
        }
      ]
      const mockResponse: SearchResponse = {
        query,
        total: 1,
        results: mockResults
      }

      mockFetchData(mockResponse)

      const result = await SearchRepository.search(query)

      expect(globalThis.fetch).toHaveBeenCalledTimes(1)
      expect(globalThis.fetch).toHaveBeenCalledWith(`/api/search?q=${encodeURIComponent(query)}`)
      expect(result).toEqual(mockResponse)
    })

    test('should call search api with project filter', async () => {
      const query = 'test'
      const project = 'my-project'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { project })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining(`project=${project}`)
      )
    })

    test('should call search api with version filter', async () => {
      const query = 'test'
      const version = '1.0.0'
      const mockResponse: SearchResponse = {
        query,
        total: 0,
        results: []
      }

      mockFetchData(mockResponse)

      await SearchRepository.search(query, { version })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining(`version=${version}`)
      )
    })

    test('should call search api with include_hidden=true', async () => {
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

    test('should return empty results on error', async () => {
      const query = 'test'

      mockFetchError()
      console.error = vi.fn()

      const result = await SearchRepository.search(query)

      expect(result.query).toEqual(query)
      expect(result.total).toEqual(0)
      expect(result.results).toEqual([])
    })
  })

  describe('getSearchResultUrl', () => {
    test('should return correct url for search result', () => {
      const result = {
        project: 'test-project',
        version: '1.0.0',
        file_path: 'docs/guide.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).toEqual(`/doc/${result.project}/${result.version}/${result.file_path}`)
    })

    test('should return correct url for index.html', () => {
      const result = {
        project: 'my-project',
        version: 'latest',
        file_path: 'index.html'
      }

      const url = SearchRepository.getSearchResultUrl(result)

      expect(url).toEqual('/doc/my-project/latest/index.html')
    })
  })
})
