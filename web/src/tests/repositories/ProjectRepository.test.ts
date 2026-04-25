/* eslint-disable @typescript-eslint/no-explicit-any */
// -> we need any for our mocks

import ProjectDetails from '../../models/ProjectDetails'
import { type Project } from '../../models/ProjectsResponse'
import ProjectRepository, { ProjectError, ProjectErrorType } from '../../repositories/ProjectRepository'
const mockFetchData = (fetchData: any): void => {
  globalThis.fetch = vi.fn().mockImplementation(
    async () =>
      await Promise.resolve({
        ok: true,
        json: async () => await Promise.resolve(fetchData)
      })
  )
}

const mockFetchStatus = (status: number, message?: string): void => {
  globalThis.fetch = vi.fn().mockImplementation(
    async () =>
      await Promise.resolve({
        ok: false,
        status,
        json: async () => await Promise.resolve({ message: message ?? 'Error' })
      })
  )
}

const mockFetchNetworkError = (): void => {
  globalThis.fetch = vi.fn().mockImplementation(() => {
    throw new Error('Network error')
  })
}

describe('get versions', () => {
  test('should return versions', async () => {
    const projectName = 'test'
    const versions = ['1.0.0', '2.0.0']
    const responseData = versions.map(
      (version) => new ProjectDetails(version, ['tag'], false, new Date())
    )

    mockFetchData({ versions: responseData })

    const result = await ProjectRepository.getVersions(projectName)

    expect(result).toEqual(responseData)
  })

  test('should throw ProjectError with ProjectNotFound type on 404', async () => {
    const projectName = 'nonexistent-project'

    mockFetchStatus(404, 'Project not found')

    await expect(ProjectRepository.getVersions(projectName)).rejects.toThrow(ProjectError)
    await expect(ProjectRepository.getVersions(projectName)).rejects.toMatchObject({
      type: ProjectErrorType.ProjectNotFound,
      message: expect.stringContaining(projectName)
    })
  })

  test('should throw ProjectError with NetworkError type on other status codes', async () => {
    const projectName = 'test-project'

    mockFetchStatus(500, 'Internal server error')

    await expect(ProjectRepository.getVersions(projectName)).rejects.toThrow(ProjectError)
    await expect(ProjectRepository.getVersions(projectName)).rejects.toMatchObject({
      type: ProjectErrorType.NetworkError,
      details: 'Internal server error'
    })
  })

  test('should throw ProjectError with NetworkError type on network failure', async () => {
    const projectName = 'test-project'

    mockFetchNetworkError()

    await expect(ProjectRepository.getVersions(projectName)).rejects.toThrow(ProjectError)
    await expect(ProjectRepository.getVersions(projectName)).rejects.toMatchObject({
      type: ProjectErrorType.NetworkError,
      details: 'Network error'
    })
  })
})

describe('get project logo url', () => {
  test('should return the correct url', () => {
    const projectName = 'test-project'

    const result = ProjectRepository.getProjectLogoURL(projectName)

    expect(result).toEqual(`/doc/${projectName}/logo`)
  })
})

describe('get project docs url', () => {
  test('should return the correct url without path', () => {
    const projectName = 'test-project'
    const version = '1.0.0'

    const result = ProjectRepository.getProjectDocsURL(projectName, version)

    expect(result).toEqual(`/doc/${projectName}/${version}/`)
  })

  test('should return the correct url with path', () => {
    const projectName = 'test-project'
    const version = '1.0.0'
    const path = 'path/to/file'

    const result = ProjectRepository.getProjectDocsURL(
      projectName,
      version,
      path
    )

    expect(result).toEqual(`/doc/${projectName}/${version}/${path}`)
  })
})

describe('upload', () => {
  test('should post file', async () => {
    const project = 'test-project'
    const version = '1.0.0'

    mockFetchData({ message: 'Documentation was uploaded successfully' })

    const body = new FormData()
    body.append('file', new Blob([''], { type: 'text/plain' }))

    const { success, message } = await ProjectRepository.upload(
      project,
      version,
      body
    )

    expect(globalThis.fetch).toHaveBeenCalledTimes(1)
    expect(globalThis.fetch).toHaveBeenCalledWith(`/api/${project}/${version}`, {
      body,
      method: 'POST'
    })

    expect(success).toEqual(true)
    expect(message).toEqual('Documentation was uploaded successfully')
  })

  test('should throw version already exists on 401 status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'

    mockFetchStatus(401)

    const body = new FormData()
    body.append('file', new Blob([''], { type: 'text/plain' }))

    const { success, message } = await ProjectRepository.upload(
      project,
      version,
      body
    )

    expect(success).toEqual(false)
    expect(message).toEqual(
      'Failed to upload documentation: Version already exists'
    )
  })

  test('should throw server unreachable on 504 status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'

    mockFetchStatus(504)

    const body = new FormData()
    body.append('file', new Blob([''], { type: 'text/plain' }))

    const { success, message } = await ProjectRepository.upload(
      project,
      version,
      body
    )

    expect(success).toEqual(false)
    expect(message).toEqual(
      'Failed to upload documentation: Server unreachable'
    )
  })

  test('should throw error on other status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'

    mockFetchStatus(500, 'Test Error')

    const body = new FormData()
    body.append('file', new Blob([''], { type: 'text/plain' }))

    const { success, message } = await ProjectRepository.upload(
      project,
      version,
      body
    )

    expect(success).toEqual(false)
    expect(message).toEqual('Failed to upload documentation: Test Error')
  })
})

describe('claim project', () => {
  test('should call claim api with project name', async () => {
    const project = 'test-project'

    mockFetchData({ token: 'test-token' })

    const respToken = await ProjectRepository.claim(project)

    expect(globalThis.fetch).toHaveBeenCalledTimes(1)
    expect(globalThis.fetch).toHaveBeenCalledWith(`/api/${project}/claim`)
    expect(respToken.token).toEqual('test-token')
  })

  test('should throw error when project already claimed', async () => {
    const project = 'test-project'

    mockFetchStatus(409, `Project ${project} is already claimed!`)

    await expect(ProjectRepository.claim(project)).rejects.toThrow(
      `Project ${project} is already claimed!`
    )
  })

  test('should throw server unreachable on 504 status code', async () => {
    const project = 'test-project'

    mockFetchStatus(504)

    await expect(ProjectRepository.claim(project)).rejects.toThrow(
      'Failed to claim project: Server unreachable'
    )
  })
})

describe('deleteDoc', () => {
  test('should call delete api with project name and version', async () => {
    const project = 'test-project'
    const version = '1.0.0'
    const token = 'test-token'

    mockFetchData({})

    await ProjectRepository.deleteDoc(project, version, token)

    expect(globalThis.fetch).toHaveBeenCalledTimes(1)
    expect(globalThis.fetch).toHaveBeenCalledWith(`/api/${project}/${version}`, {
      method: 'DELETE',
      headers: { 'Docat-Api-Key': token }
    })
  })

  test('should throw invalid token on 401 status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'
    const token = 'test-token'

    mockFetchStatus(401)

    await expect(
      ProjectRepository.deleteDoc(project, version, token)
    ).rejects.toThrow('Failed to delete documentation: Invalid token')
  })

  test('should throw server unreachable on 504 status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'
    const token = 'test-token'

    mockFetchStatus(504)

    await expect(
      ProjectRepository.deleteDoc(project, version, token)
    ).rejects.toThrow('Failed to delete documentation: Server unreachable')
  })

  test('should throw error on other status code', async () => {
    const project = 'test-project'
    const version = '1.0.0'
    const token = 'test-token'
    const error = 'Test Error'

    mockFetchStatus(500, error)

    await expect(
      ProjectRepository.deleteDoc(project, version, token)
    ).rejects.toThrow(`Failed to delete documentation: ${error}`)
  })
})

describe('compare versions', () => {
  describe('语义化版本排序', () => {
    test('应该按降序排列语义化版本（新版本在前）', () => {
      expect(
        ProjectRepository.compareVersions({ name: '0.0.0' }, { name: '0.0.1' })
      ).toBeGreaterThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '0.0.1' }, { name: '0.0.0' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.0.0' }, { name: '0.0.1' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '0.0.1' }, { name: '1.0.0' })
      ).toBeGreaterThan(0)
    })

    test('应该正确处理主版本号、次版本号、修订号的比较', () => {
      expect(
        ProjectRepository.compareVersions({ name: '2.0.0' }, { name: '1.9.9' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.10.0' }, { name: '1.2.0' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.2.0' }, { name: '1.10.0' })
      ).toBeGreaterThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.0.10' }, { name: '1.0.9' })
      ).toBeLessThan(0)
    })

    test('应该正确处理不完整的语义化版本', () => {
      expect(
        ProjectRepository.compareVersions({ name: '1.2.0' }, { name: '1.0' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.2' }, { name: '2.0.0' })
      ).toBeGreaterThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1' }, { name: '1.0.0' })
      ).toEqual(0)
    })
  })

  describe('latest 版本优先', () => {
    test('名称为 latest 的版本应该排在最前面', () => {
      expect(
        ProjectRepository.compareVersions({ name: 'latest' }, { name: '1.0.0' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.0.0' }, { name: 'latest' })
      ).toBeGreaterThan(0)
    })

    test('带有 latest 标签的版本应该排在最前面', () => {
      expect(
        ProjectRepository.compareVersions({ name: '1.0.0', tags: ['latest'] }, { name: '2.0.0' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '2.0.0' }, { name: '1.0.0', tags: ['latest'] })
      ).toBeGreaterThan(0)
    })

    test('两个 latest 版本应该相等', () => {
      expect(
        ProjectRepository.compareVersions({ name: 'latest' }, { name: '1.0.0', tags: ['latest'] })
      ).toEqual(0)
      expect(
        ProjectRepository.compareVersions({ name: '1.0.0', tags: ['latest'] }, { name: 'latest' })
      ).toEqual(0)
    })
  })

  describe('非语义化版本处理', () => {
    test('两个非语义化版本应该按字符串比较', () => {
      expect(
        ProjectRepository.compareVersions({ name: 'a' }, { name: 'b' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: 'b' }, { name: 'a' })
      ).toBeGreaterThan(0)
      expect(
        ProjectRepository.compareVersions({ name: 'alpha' }, { name: 'beta' })
      ).toBeLessThan(0)
    })

    test('语义化版本应该排在非语义化版本前面', () => {
      expect(
        ProjectRepository.compareVersions({ name: '1.0.0' }, { name: '0.0.2a' })
      ).toBeLessThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '0.0.2a' }, { name: '1.0.0' })
      ).toBeGreaterThan(0)
      expect(
        ProjectRepository.compareVersions({ name: '0.0.10' }, { name: '0.0.2a' })
      ).toBeLessThan(0)
    })
  })

  describe('混合场景排序', () => {
    test('应该按正确顺序排列混合版本', () => {
      const versions = [
        { name: '1.0.0', tags: [] },
        { name: '1.10.0', tags: [] },
        { name: '1.2.0', tags: [] },
        { name: 'latest', tags: [] },
        { name: '0.0.2a', tags: [] },
        { name: '2.0.0', tags: ['latest'] },
        { name: 'alpha', tags: [] },
      ]

      const sorted = [...versions].sort((a, b) => ProjectRepository.compareVersions(a, b))

      expect(sorted[0].name).toBe('latest')
      expect(sorted[1].name).toBe('2.0.0')
      expect(sorted[2].name).toBe('1.10.0')
      expect(sorted[3].name).toBe('1.2.0')
      expect(sorted[4].name).toBe('1.0.0')
      expect(sorted[5].name).toBe('0.0.2a')
      expect(sorted[6].name).toBe('alpha')
    })

    test('用户遇到的问题场景：1.10.0 应该排在 1.2.0 前面', () => {
      const versions = [
        { name: '1.10.0', tags: [] },
        { name: '1.2.0', tags: [] },
        { name: '1.0.0', tags: [] },
      ]

      const sorted = [...versions].sort((a, b) => ProjectRepository.compareVersions(a, b))

      expect(sorted[0].name).toBe('1.10.0')
      expect(sorted[1].name).toBe('1.2.0')
      expect(sorted[2].name).toBe('1.0.0')
    })

    test('latest + 普通 semver + 异常版本混合排序', () => {
      const versions = [
        { name: '1.0.0', tags: [] },
        { name: 'latest', tags: [] },
        { name: '2.0.0', tags: [] },
        { name: 'unstable', tags: [] },
        { name: '1.5.0', tags: [] },
        { name: 'v1.0.0', tags: [] },
        { name: '0.9.0', tags: [] },
      ]

      const sorted = [...versions].sort((a, b) => ProjectRepository.compareVersions(a, b))

      expect(sorted[0].name).toBe('latest')
      expect(sorted[1].name).toBe('2.0.0')
      expect(sorted[2].name).toBe('1.5.0')
      expect(sorted.map(v => v.name).slice(3, 5)).toEqual(expect.arrayContaining(['1.0.0', 'v1.0.0']))
      expect(sorted[5].name).toBe('0.9.0')
      expect(sorted[6].name).toBe('unstable')
    })
  })
})

describe('favories', () => {
  test('should add and remove favourite projects correctly', () => {
    const project = 'test-project'

    expect(ProjectRepository.isFavorite(project)).toBe(false)

    ProjectRepository.setFavorite(project, false)
    expect(ProjectRepository.isFavorite(project)).toBe(false)

    ProjectRepository.setFavorite(project, true)
    expect(ProjectRepository.isFavorite(project)).toBe(true)

    ProjectRepository.setFavorite(project, false)
    expect(ProjectRepository.isFavorite(project)).toBe(false)
  })
})

describe('filterHiddenVersions', () => {
  test('should remove hidden versions', () => {
    const shownVersion: ProjectDetails = {
      name: 'v-2',
      tags: ['stable'],
      hidden: false,
      timestamp: new Date()
    }

    const hiddenVersion: ProjectDetails = {
      name: 'v-1',
      tags: ['latest'],
      hidden: true,
      timestamp: new Date()
    }

    const allProjects: Project[] = [
      {
        name: 'test-project-1',
        storage: "1 MB",
        versions: [shownVersion, hiddenVersion],
        logo: false
      }
    ]

    const shownProjects: Project[] = [
      {
        name: 'test-project-1',
        storage: "1 MB",
        versions: [shownVersion],
        logo: false
      }
    ]

    const result = ProjectRepository.filterHiddenVersions(allProjects)
    expect(result).toStrictEqual(shownProjects)
  })
  test('should remove the whole project if no shown versions are present', () => {
    const allProjects: Project[] = [
      {
        name: 'test-project-1',
        storage: "1 MB",
        versions: [
          {
            name: 'v-1',
            tags: ['latest'],
            hidden: true,
            timestamp: new Date()
          }
        ],
        logo: true
      }
    ]

    const result = ProjectRepository.filterHiddenVersions(allProjects)
    expect(result).toStrictEqual([])
  })
})

describe('getLatestVersion', () => {
  test('should return latest version by name', () => {
    const versions: ProjectDetails[] = [
      {
        name: '1.0.0',
        hidden: false,
        tags: [],
        timestamp: new Date()
      },
      {
        name: '2.0.0',
        hidden: false,
        tags: [],
        timestamp: new Date()
      }
    ]

    const latestVersion = ProjectRepository.getLatestVersion(versions)
    expect(latestVersion).toStrictEqual(versions[1])
  })

  test('should return version with latest in name', () => {
    const versions: ProjectDetails[] = [
      {
        name: '1.0.0',
        hidden: false,
        tags: [],
        timestamp: new Date()
      },
      {
        name: 'latest',
        hidden: false,
        tags: [],
        timestamp: new Date()
      }
    ]

    const latestVersion = ProjectRepository.getLatestVersion(versions)
    expect(latestVersion).toStrictEqual(versions[1])
  })

  test('should return version with latest tag', () => {
    const versions: ProjectDetails[] = [
      {
        name: '1.0.0',
        hidden: false,
        tags: ['latest'],
        timestamp: new Date()
      },
      {
        name: '2.0.0',
        hidden: false,
        tags: [],
        timestamp: new Date()
      }
    ]

    const latestVersion = ProjectRepository.getLatestVersion(versions)
    expect(latestVersion).toStrictEqual(versions[0])
  })

  test('should prefer version with latest in name over latest tag', () => {
    const versions: ProjectDetails[] = [
      {
        name: 'latest',
        hidden: false,
        tags: [],
        timestamp: new Date()
      },
      {
        name: '1.0.0',
        hidden: false,
        tags: ['latest'],
        timestamp: new Date()
      }
    ]

    const latestVersion = ProjectRepository.getLatestVersion(versions)
    expect(latestVersion).toStrictEqual(versions[0])
  })
})

describe('parseDate', () => {
  test('should return null for null and undefined', () => {
    expect(ProjectRepository.parseDate(null)).toBeNull()
    expect(ProjectRepository.parseDate(undefined)).toBeNull()
  })

  test('should return the same Date object when passed a Date', () => {
    const date = new Date('2023-01-15T10:30:00Z')
    expect(ProjectRepository.parseDate(date)).toBe(date)
  })

  test('should parse ISO string correctly', () => {
    const isoString = '2023-01-15T10:30:00.000Z'
    const result = ProjectRepository.parseDate(isoString)
    expect(result).not.toBeNull()
    expect(result?.toISOString()).toBe(isoString)
  })

  test('should parse ISO string without milliseconds', () => {
    const isoString = '2023-01-15T10:30:00Z'
    const result = ProjectRepository.parseDate(isoString)
    expect(result).not.toBeNull()
    expect(result?.getTime()).toBe(new Date(isoString).getTime())
  })

  test('should parse millisecond timestamp correctly', () => {
    const msTimestamp = 1673778600000
    const result = ProjectRepository.parseDate(msTimestamp)
    expect(result).not.toBeNull()
    expect(result?.getTime()).toBe(msTimestamp)
  })

  test('should parse second timestamp correctly', () => {
    const secTimestamp = 1673778600
    const result = ProjectRepository.parseDate(secTimestamp)
    expect(result).not.toBeNull()
    expect(result?.getTime()).toBe(secTimestamp * 1000)
  })

  test('should parse stringified millisecond timestamp', () => {
    const msTimestamp = '1673778600000'
    const result = ProjectRepository.parseDate(msTimestamp)
    expect(result).not.toBeNull()
    expect(result?.getTime()).toBe(1673778600000)
  })

  test('should parse stringified second timestamp', () => {
    const secTimestamp = '1673778600'
    const result = ProjectRepository.parseDate(secTimestamp)
    expect(result).not.toBeNull()
    expect(result?.getTime()).toBe(1673778600 * 1000)
  })

  test('should return null for empty string', () => {
    expect(ProjectRepository.parseDate('')).toBeNull()
  })

  test('should return null for invalid date string', () => {
    expect(ProjectRepository.parseDate('not-a-valid-date')).toBeNull()
  })

  test('should return null for NaN', () => {
    expect(ProjectRepository.parseDate(Number.NaN)).toBeNull()
  })

  test('should return null for Infinity', () => {
    expect(ProjectRepository.parseDate(Number.POSITIVE_INFINITY)).toBeNull()
    expect(ProjectRepository.parseDate(Number.NEGATIVE_INFINITY)).toBeNull()
  })

  test('should handle various date formats', () => {
    const testCases = [
      { input: '2023-01-15', expected: new Date('2023-01-15') },
      { input: '2023-01-15T10:30:00', expected: new Date('2023-01-15T10:30:00') },
      { input: '2023/01/15', expected: new Date('2023/01/15') },
      { input: 'Jan 15, 2023', expected: new Date('Jan 15, 2023') },
    ]

    testCases.forEach(({ input, expected }) => {
      const result = ProjectRepository.parseDate(input)
      expect(result).not.toBeNull()
      if (result && !Number.isNaN(expected.getTime())) {
        expect(result.getTime()).not.toBeNaN()
      }
    })
  })

  test('should handle edge cases without crashing', () => {
    const edgeCases = [
      {},
      [],
      () => {},
      true,
      false,
      Symbol('date'),
      BigInt(123456),
    ]

    edgeCases.forEach((input) => {
      const result = ProjectRepository.parseDate(input)
      expect(result).toBeNull()
    })
  })
})
