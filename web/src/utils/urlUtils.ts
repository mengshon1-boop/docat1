export const buildBrowserUrl = (
  project: string,
  version: string,
  page: string,
  hash: string,
  hideUi: boolean,
  existingSearchParams?: URLSearchParams
): string => {
  const searchParams = new URLSearchParams(existingSearchParams)

  if (hideUi) {
    searchParams.set('hide-ui', '')
  } else {
    searchParams.delete('hide-ui')
  }

  const queryString = searchParams.toString()
  const queryPart = queryString ? `?${queryString}` : ''

  return `/${project}/${version}/${page}${queryPart}${hash}`
}
