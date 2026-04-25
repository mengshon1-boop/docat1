export const buildBrowserUrl = (
  project: string,
  version: string,
  page: string,
  hash: string,
  hideUi: boolean
): string => {
  const searchParams = new URLSearchParams()

  if (hideUi) {
    searchParams.set('hide-ui', '')
  }

  const queryString = searchParams.toString()
  const queryPart = queryString ? `?${queryString}` : ''

  return `/${project}/${version}/${page}${queryPart}${hash}`
}
