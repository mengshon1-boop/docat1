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

  describe('分享链接不应该包含追踪类参数', () => {
    test('当 hideUi 为 false 时，不应该包含任何 query 参数', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        false
      )
      expect(result).not.toContain('?')
      expect(result).not.toContain('utm_source')
      expect(result).not.toContain('referrer')
    })

    test('当 hideUi 为 true 时，只应该包含 hide-ui 参数', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        true
      )
      expect(result).toContain('hide-ui=')
      expect(result).not.toContain('utm_source')
      expect(result).not.toContain('referrer')
      expect(result).not.toContain('&')
    })

    test('应该保留 hash（页面内容的一部分）', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section-heading',
        false
      )
      expect(result).toContain('#section-heading')
    })

    test('hide-ui 和 hash 应该正确共存', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '#section-heading',
        true
      )
      expect(result).toContain('?hide-ui=')
      expect(result).toContain('#section-heading')
      expect(result.indexOf('?')).toBeLessThan(result.indexOf('#'))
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

    test('版本切换时 hide-ui 选项独立控制', () => {
      const resultWithHideUi = buildBrowserUrl(
        'my-project',
        '1.0.0',
        'docs/intro',
        '',
        true
      )
      
      const resultWithoutHideUi = buildBrowserUrl(
        'my-project',
        '2.0.0',
        'docs/intro',
        '',
        false
      )

      expect(resultWithHideUi).toContain('?hide-ui=')
      expect(resultWithoutHideUi).not.toContain('?')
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

    test('当页面路径为空但有 hide-ui 时应该生成正确的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        '',
        '',
        true
      )
      expect(result).toEqual('/my-project/1.0.0/?hide-ui=')
    })

    test('当页面路径为空但有 hash 时应该生成正确的 URL', () => {
      const result = buildBrowserUrl(
        'my-project',
        '1.0.0',
        '',
        '#top',
        false
      )
      expect(result).toEqual('/my-project/1.0.0/#top')
    })
  })
})
