import { buildBrowserUrl } from '../../utils/urlUtils'

describe('buildBrowserUrl', () => {
  describe('普通页面（无额外 query 参数）', () => {
    test('应该生成不带 query 参数的基础 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        false
      )
      expect(result).toEqual('/my-project/1.0.0/docs/intro')
    })

    test('应该生成带有 hash 的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section1',
        false
      )
      expect(result).toEqual('/my-project/1.0.0/docs/intro#section1')
    })

    test('当 hideUi 为 true 时，应该添加 hide-ui 参数', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        true
      )
      expect(result).toEqual('/my-project/1.0.0/docs/intro?hide-ui=')
    })

    test('当 hideUi 为 true 且有 hash 时，应该正确组合参数和 hash', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section1',
        true
      )
      expect(result).toEqual('/my-project/1.0.0/docs/intro?hide-ui=#section1')
    })
  })

  describe('带 query 参数的页面', () => {
    test('应该保留现有的 query 参数', () => {
      const existingParams = new URLSearchParams('utm_source=email&referrer=github')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        false,
        existingParams
      )
      expect(result).toContain('utm_source=email')
      expect(result).toContain('referrer=github')
    })

    test('当 hideUi 为 true 时，应该保留现有参数并添加 hide-ui', () => {
      const existingParams = new URLSearchParams('utm_source=email')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        true,
        existingParams
      )
      expect(result).toContain('utm_source=email')
      expect(result).toContain('hide-ui=')
    })

    test('当 hideUi 为 false 时，应该移除现有的 hide-ui 参数', () => {
      const existingParams = new URLSearchParams('hide-ui=&utm_source=email')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        false,
        existingParams
      )
      expect(result).toContain('utm_source=email')
      expect(result).not.toContain('hide-ui')
    })

    test('当 hideUi 为 true 时，应该覆盖现有的 hide-ui 值', () => {
      const existingParams = new URLSearchParams('hide-ui=false')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        true,
        existingParams
      )
      expect(result).toEqual('/my-project/1.0.0/docs/intro?hide-ui=')
    })

    test('应该正确组合多个 query 参数、hash 和 hide-ui', () => {
      const existingParams = new URLSearchParams('utm_source=email&referrer=github')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section1',
        true,
        existingParams
      )
      expect(result).toContain('utm_source=email')
      expect(result).toContain('referrer=github')
      expect(result).toContain('hide-ui=')
      expect(result).toContain('#section1')
    })
  })

  describe('版本切换场景', () => {
    test('使用 latest 版本时应该生成正确的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        'latest',
        'docs/intro',
        '',
        false
      )
      expect(result).toEqual('/my-project/latest/docs/intro')
    })

    test('使用具体版本号时应该生成正确的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '2.0.0',
        'docs/intro',
        '',
        false
      )
      expect(result).toEqual('/my-project/2.0.0/docs/intro')
    })

    test('版本切换时应该保留 query 参数', () => {
      const existingParams = new URLSearchParams('utm_source=email')
      
      const resultV1 = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        false,
        existingParams
      )
      
      const resultV2 = buildBrowserUrl(
        'my-project',
        '2.0.0',
        'docs/intro',
        '',
        false,
        existingParams
      )

      expect(resultV1).toEqual('/my-project/1.0.0/docs/intro?utm_source=email')
      expect(resultV2).toEqual('/my-project/2.0.0/docs/intro?utm_source=email')
    })

    test('版本切换时应该保留 hash', () => {
      const resultV1 = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section1',
        false
      )
      
      const resultV2 = buildBrowserUrl(
        'my-project',
        '2.0.0',
        'docs/intro',
        '#section1',
        false
      )

      expect(resultV1).toEqual('/my-project/1.0.0/docs/intro#section1')
      expect(resultV2).toEqual('/my-project/2.0.0/docs/intro#section1')
    })
  })

  describe('空页面路径', () => {
    test('当页面路径为空时应该生成正确的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        '',
        '',
        false
      )
      expect(result).toEqual('/my-project/1.0.0/')
    })

    test('当页面路径为空但有 query 参数时应该生成正确的 URL', () => {
      const existingParams = new URLSearchParams('utm_source=email')
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        '',
        '',
        false,
        existingParams
      )
      expect(result).toEqual('/my-project/1.0.0/?utm_source=email')
    })
  })
})
