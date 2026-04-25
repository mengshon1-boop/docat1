import { useEffect, useState, JSX } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import {
  CircularProgress,
  Box,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  SelectChangeEvent,
} from '@mui/material'
import SearchOutlinedIcon from '@mui/icons-material/SearchOutlined'
import { type SearchResult as SearchResultType, type SearchResponse } from '../models/SearchResult'
import SearchRepository from '../repositories/SearchRepository'
import ProjectRepository from '../repositories/ProjectRepository'
import { type Project } from '../models/ProjectsResponse'
import { useProjects } from '../data-providers/ProjectDataProvider'
import Header from '../components/Header'
import Footer from '../components/Footer'
import LoadingPage from './LoadingPage'
import styles from './../style/pages/Search.module.css'

export default function Search(): JSX.Element {
  const [searchParams, setSearchParams] = useSearchParams()
  const { projects } = useProjects()

  const [query, setQuery] = useState<string>('')
  const [selectedProject, setSelectedProject] = useState<string>('')
  const [selectedVersion, setSelectedVersion] = useState<string>('')
  const [includeHidden, setIncludeHidden] = useState<boolean>(false)
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [projectVersions, setProjectVersions] = useState<{ name: string; tags: string[] }[]>([])

  useEffect(() => {
    const q = searchParams.get('q') || ''
    const project = searchParams.get('project') || ''
    const version = searchParams.get('version') || ''
    const hidden = searchParams.get('include_hidden') === 'true'

    setQuery(q)
    setSelectedProject(project)
    setSelectedVersion(version)
    setIncludeHidden(hidden)

    if (q) {
      performSearch(q, project, version, hidden)
    }
  }, [searchParams])

  useEffect(() => {
    if (selectedProject && projects) {
      const project = projects.find((p) => p.name === selectedProject)
      if (project) {
        setProjectVersions(project.versions)
      } else {
        setProjectVersions([])
      }
    } else {
      setProjectVersions([])
    }

    if (!selectedProject) {
      setSelectedVersion('')
    }
  }, [selectedProject, projects])

  const performSearch = async (
    q: string,
    project: string,
    version: string,
    hidden: boolean
  ): Promise<void> => {
    if (!q.trim()) {
      setSearchResults(null)
      return
    }

    setLoading(true)
    try {
      const results = await SearchRepository.search(q, {
        project: project || undefined,
        version: version || undefined,
        includeHidden: hidden,
      })
      setSearchResults(results)
    } catch (e) {
      console.error('Search failed:', e)
      setSearchResults({
        query: q,
        total: 0,
        results: [],
      })
    } finally {
      setLoading(false)
    }
  }

  const updateSearch = (newQuery: string, newProject: string, newVersion: string, newHidden: boolean): void => {
    const params: Record<string, string> = {}

    if (newQuery) {
      params.q = newQuery
    }
    if (newProject) {
      params.project = newProject
    }
    if (newVersion) {
      params.version = newVersion
    }
    if (newHidden) {
      params.include_hidden = 'true'
    }

    setSearchParams(params)
  }

  const handleProjectChange = (event: SelectChangeEvent<string>): void => {
    const newProject = event.target.value
    updateSearch(query, newProject, '', includeHidden)
  }

  const handleVersionChange = (event: SelectChangeEvent<string>): void => {
    const newVersion = event.target.value
    updateSearch(query, selectedProject, newVersion, includeHidden)
  }

  const handleIncludeHiddenChange = (event: SelectChangeEvent<string>): void => {
    const newHidden = event.target.value === 'true'
    updateSearch(query, selectedProject, selectedVersion, newHidden)
  }

  const clearFilters = (): void => {
    updateSearch(query, '', '', false)
  }

  document.title = `Search: ${query} | docat`

  if (projects == null) {
    return <LoadingPage />
  }

  return (
    <div>
      <Header />

      <div className={styles['search-container']}>
        <div className={styles['search-header']}>
          <Typography className={styles['search-title']}>
            Search Documentation
          </Typography>

          <div className={styles['search-filters']}>
            <FormControl sx={{ minWidth: 200 }} size="small">
              <InputLabel id="project-filter-label">Project</InputLabel>
              <Select
                labelId="project-filter-label"
                value={selectedProject}
                label="Project"
                onChange={handleProjectChange}
              >
                <MenuItem value="">All Projects</MenuItem>
                {projects.map((project: Project) => (
                  <MenuItem key={project.name} value={project.name}>
                    {project.name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            {selectedProject && projectVersions.length > 0 && (
              <FormControl sx={{ minWidth: 150 }} size="small">
                <InputLabel id="version-filter-label">Version</InputLabel>
                <Select
                  labelId="version-filter-label"
                  value={selectedVersion}
                  label="Version"
                  onChange={handleVersionChange}
                >
                  <MenuItem value="">All Versions</MenuItem>
                  {projectVersions.map((version) => (
                    <MenuItem key={version.name} value={version.name}>
                      {version.name}
                      {version.tags.length > 0 && (
                        <span style={{ marginLeft: 8, opacity: 0.6 }}>
                          ({version.tags.join(', ')})
                        </span>
                      )}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}

            <FormControl sx={{ minWidth: 150 }} size="small">
              <InputLabel id="hidden-filter-label">Hidden Versions</InputLabel>
              <Select
                labelId="hidden-filter-label"
                value={includeHidden ? 'true' : 'false'}
                label="Hidden Versions"
                onChange={handleIncludeHiddenChange}
              >
                <MenuItem value="false">Exclude Hidden</MenuItem>
                <MenuItem value="true">Include Hidden</MenuItem>
              </Select>
            </FormControl>

            {(selectedProject || selectedVersion || includeHidden) && (
              <Chip
                label="Clear Filters"
                onClick={clearFilters}
                size="small"
                color="primary"
                variant="outlined"
              />
            )}
          </div>
        </div>

        {loading ? (
          <div className={styles['loading-container']}>
            <CircularProgress />
          </div>
        ) : searchResults ? (
          <>
            {searchResults.total > 0 ? (
              <>
                <div className={styles['results-count']}>
                  Found {searchResults.total} result{searchResults.total !== 1 ? 's' : ''} for &quot;{searchResults.query}&quot;
                </div>

                {searchResults.results.map((result: SearchResultType, index: number) => (
                  <SearchResultCard key={index} result={result} />
                ))}
              </>
            ) : (
              <div className={styles['no-results']}>
                <div className={styles['no-results-icon']}>
                  <SearchOutlinedIcon sx={{ fontSize: 64, opacity: 0.3 }} />
                </div>
                <div className={styles['no-results-text']}>
                  No results found for &quot;{searchResults.query}&quot;
                </div>
                <Typography sx={{ mt: 2, opacity: 0.6 }}>
                  Try different keywords or adjust your filters.
                </Typography>
              </div>
            )}
          </>
        ) : query ? (
          <div className={styles['no-results']}>
            <Typography sx={{ opacity: 0.6 }}>
              Enter a search query to find documentation.
            </Typography>
          </div>
        ) : (
          <div className={styles['no-results']}>
            <div className={styles['no-results-icon']}>
              <SearchOutlinedIcon sx={{ fontSize: 64, opacity: 0.3 }} />
            </div>
            <div className={styles['no-results-text']}>
              Search across all documentation
            </div>
            <Typography sx={{ mt: 2, opacity: 0.6 }}>
              Use the search bar at the top to find documents by content, filename, or project.
            </Typography>
          </div>
        )}
      </div>

      <Footer />
    </div>
  )
}

interface SearchResultCardProps {
  result: SearchResultType
}

function SearchResultCard({ result }: SearchResultCardProps): JSX.Element {
  const resultUrl = SearchRepository.getSearchResultUrl(result)

  return (
    <div className={styles['result-card']}>
      <Link to={resultUrl} className={styles['result-link']}>
        <div className={styles['result-header']}>
          <div>
            <div className={styles['result-title']}>
              {result.file_name}
              {result.hidden && (
                <span className={styles['hidden-badge']} style={{ marginLeft: 8 }}>
                  Hidden
                </span>
              )}
            </div>
            <div className={styles['result-path']}>
              {result.project} / {result.version} / {result.file_path}
            </div>
          </div>
          <div className={styles['result-meta']}>
            <span className={styles['project-badge']}>{result.project}</span>
            <span className={styles['version-badge']}>{result.version}</span>
          </div>
        </div>

        {result.snippet && (
          <div className={styles['result-snippet']}>
            {result.snippet}
          </div>
        )}
      </Link>
    </div>
  )
}
