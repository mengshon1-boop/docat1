import { useEffect, useState, JSX } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  History as HistoryIcon,
  CompareArrows,
  ArrowBack,
  FileCopy,
  Image,
  Description,
  InsertDriveFile,
  ErrorOutlined
} from '@mui/icons-material';
import {
  Box,
  Button,
  Typography,
  CircularProgress,
  Paper,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Checkbox,
  FormControlLabel,
  Chip,
  IconButton
} from '@mui/material';
import Header from '../components/Header';
import Footer from '../components/Footer';
import LoadingPage from './LoadingPage';
import type ProjectDetails from '../models/ProjectDetails';
import type { FileInfo } from '../models/VersionDiff';
import ProjectRepository, { ProjectError } from '../repositories/ProjectRepository';
import styles from './../style/pages/History.module.css';

export default function History(): JSX.Element {
  const navigate = useNavigate()
  const params = useParams()
  const project = params.project ?? ''

  const [versions, setVersions] = useState<ProjectDetails[]>([])
  const [selectedVersion, setSelectedVersion] = useState<string | null>(null)
  const [selectedVersionsForCompare, setSelectedVersionsForCompare] = useState<[string | null, string | null]>([null, null])
  const [files, setFiles] = useState<FileInfo[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [loadingFiles, setLoadingFiles] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  document.title = `History | ${project} | docat`

  useEffect(() => {
    const loadVersions = async () => {
      try {
        setLoading(true)
        setError(null)
        let allVersions = await ProjectRepository.getVersions(project)
        allVersions = allVersions.sort((a, b) =>
          ProjectRepository.compareVersions(a, b)
        )
        setVersions(allVersions)
      } catch (e) {
        console.error(e)
        if (e instanceof ProjectError) {
          setError(e.message)
        } else {
          setError('Failed to load project versions')
        }
      } finally {
        setLoading(false)
      }
    }

    if (project) {
      loadVersions()
    }
  }, [project])

  useEffect(() => {
    const loadFiles = async () => {
      if (!selectedVersion) {
        setFiles([])
        return
      }

      try {
        setLoadingFiles(true)
        setError(null)
        const fileList = await ProjectRepository.getVersionFiles(project, selectedVersion)
        setFiles(fileList.files)
      } catch (e) {
        console.error(e)
        if (e instanceof ProjectError) {
          setError(e.message)
        } else {
          setError('Failed to load version files')
        }
      } finally {
        setLoadingFiles(false)
      }
    }

    loadFiles()
  }, [selectedVersion, project])

  const handleVersionSelect = (version: string): void => {
    setSelectedVersion(version)
  }

  const handleCompareCheckboxChange = (version: string, index: 0 | 1): void => {
    const newSelected = [...selectedVersionsForCompare] as [string | null, string | null]
    if (newSelected[index] === version) {
      newSelected[index] = null
    } else {
      newSelected[index] = version
    }
    setSelectedVersionsForCompare(newSelected)
  }

  const handleCompare = (): void => {
    const [v1, v2] = selectedVersionsForCompare
    if (v1 && v2) {
      navigate(`/${project}/compare/${v1}/${v2}`)
    }
  }

  const handleGoBack = (): void => {
    navigate(`/${project}`)
  }

  const getFileIcon = (file: FileInfo): JSX.Element => {
    const ext = file.name.split('.').pop()?.toLowerCase()
    if (file.is_binary) {
      if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico', 'bmp'].includes(ext ?? '')) {
        return <Image color="action" />
      }
      if (ext === 'pdf') {
        return <Description color="action" />
      }
      return <InsertDriveFile color="action" />
    }
    return <FileCopy color="action" />
  }

  const formatDate = (date: Date): string => {
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit'
    })
  }

  const formatSize = (bytes: number): string => {
    const units = ['B', 'KB', 'MB', 'GB']
    let size = bytes
    let unitIndex = 0
    while (size >= 1024 && unitIndex < units.length - 1) {
      size /= 1024
      unitIndex++
    }
    return `${size.toFixed(2)} ${units[unitIndex]}`
  }

  if (loading) {
    return <LoadingPage />
  }

  return (
    <div className={styles.history}>
      <Header />

      <div className={styles.historyContent}>
        <Box sx={{ width: { sm: '90%', md: '80%' }, maxWidth: '1200px', margin: '0 auto', padding: '24px' }}>
          <Box sx={{ display: 'flex', alignItems: 'center', marginBottom: '24px' }}>
            <IconButton onClick={handleGoBack} sx={{ marginRight: 2 }}>
              <ArrowBack />
            </IconButton>
            <Typography variant="h4" sx={{ display: 'flex', alignItems: 'center' }}>
              <Box component="span" sx={{ marginRight: 1 }}>
                <HistoryIcon />
              </Box>
              版本历史 - {project}
            </Typography>
          </Box>

          {error && (
            <Paper sx={{ padding: 3, marginBottom: 3, backgroundColor: '#fff2f0' }}>
              <Box sx={{ display: 'flex', alignItems: 'center' }}>
                <Box component="span" sx={{ marginRight: 1 }}>
                  <ErrorOutlined color="error" />
                </Box>
                <Typography color="error">{error}</Typography>
              </Box>
            </Paper>
          )}

          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 3 }}>
            <Box sx={{ flex: 1, minWidth: '300px' }}>
              <Paper sx={{ padding: 2 }}>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 2 }}>
                  <Typography variant="h6">版本列表</Typography>
                  <Box>
                    <Button
                      variant="contained"
                      startIcon={<CompareArrows />}
                      onClick={handleCompare}
                      disabled={!selectedVersionsForCompare[0] || !selectedVersionsForCompare[1]}
                      size="small"
                    >
                      对比选中版本
                    </Button>
                  </Box>
                </Box>

                <List>
                  {versions.map((version, index) => (
                    <ListItem
                      key={version.name}
                      divider={index < versions.length - 1}
                      sx={{
                        backgroundColor: selectedVersion === version.name ? 'rgba(25, 118, 210, 0.08)' : 'transparent',
                        borderRadius: 1,
                        cursor: 'pointer',
                        '&:hover': {
                          backgroundColor: selectedVersion === version.name ? 'rgba(25, 118, 210, 0.12)' : 'rgba(0, 0, 0, 0.04)'
                        }
                      }}
                      onClick={() => handleVersionSelect(version.name)}
                      secondaryAction={
                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                          <FormControlLabel
                            control={
                              <Checkbox
                                size="small"
                                checked={selectedVersionsForCompare[0] === version.name}
                                onChange={() => handleCompareCheckboxChange(version.name, 0)}
                                onClick={(e) => e.stopPropagation()}
                              />
                            }
                            label="版本1"
                            sx={{ marginRight: 1, marginLeft: 0 }}
                          />
                          <FormControlLabel
                            control={
                              <Checkbox
                                size="small"
                                checked={selectedVersionsForCompare[1] === version.name}
                                onChange={() => handleCompareCheckboxChange(version.name, 1)}
                                onClick={(e) => e.stopPropagation()}
                              />
                            }
                            label="版本2"
                            sx={{ marginLeft: 0 }}
                          />
                        </Box>
                      }
                    >
                      <ListItemText
                        primary={
                          <Box sx={{ display: 'flex', alignItems: 'center' }}>
                            <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                              {version.name}
                            </Typography>
                            {version.tags.length > 0 && (
                              <Box sx={{ marginLeft: 1 }}>
                                {version.tags.map((tag) => (
                                  <Chip key={tag} label={tag} size="small" sx={{ marginRight: 0.5 }} />
                                ))}
                              </Box>
                            )}
                            {version.hidden && (
                              <Chip label="隐藏" size="small" color="warning" sx={{ marginLeft: 1 }} />
                            )}
                          </Box>
                        }
                        secondary={formatDate(version.timestamp)}
                      />
                    </ListItem>
                  ))}

                  {versions.length === 0 && (
                    <ListItem>
                      <ListItemText primary="没有可用的版本" />
                    </ListItem>
                  )}
                </List>
              </Paper>
            </Box>

            {selectedVersion && (
              <Box sx={{ flex: 2, minWidth: '400px' }}>
                <Paper sx={{ padding: 2 }}>
                  <Typography variant="h6" sx={{ marginBottom: 2 }}>
                    版本 {selectedVersion} 的文件列表
                  </Typography>

                  {loadingFiles ? (
                    <Box sx={{ display: 'flex', justifyContent: 'center', padding: 4 }}>
                      <CircularProgress />
                    </Box>
                  ) : (
                    <List>
                      {files.map((file, index) => (
                        <ListItem key={file.path} divider={index < files.length - 1}>
                          <ListItemIcon>
                            {getFileIcon(file)}
                          </ListItemIcon>
                          <ListItemText
                            primary={file.path}
                            secondary={
                              <Box sx={{ display: 'flex', gap: 2 }}>
                                <span>大小: {formatSize(file.size)}</span>
                                <span>类型: {file.is_binary ? '二进制' : '文本'}</span>
                                <span>修改时间: {formatDate(file.last_modified)}</span>
                              </Box>
                            }
                          />
                        </ListItem>
                      ))}

                      {files.length === 0 && (
                        <ListItem>
                          <ListItemText primary="该版本没有文件" />
                        </ListItem>
                      )}
                    </List>
                  )}
                </Paper>
              </Box>
            )}
          </Box>

          <Box sx={{ marginTop: 3 }}>
            <Paper sx={{ padding: 2 }}>
              <Typography variant="h6" sx={{ marginBottom: 2 }}>使用说明</Typography>
              <Typography variant="body1" sx={{ marginBottom: 1 }}>
                1. 点击版本列表中的版本可以查看该版本的文件列表。
              </Typography>
              <Typography variant="body1" sx={{ marginBottom: 1 }}>
                2. 勾选两个版本的"版本1"和"版本2"复选框，然后点击"对比选中版本"按钮来对比两个版本之间的差异。
              </Typography>
              <Typography variant="body1">
                3. 文本文件将显示具体的新增/修改/删除内容，二进制文件将显示大小变化和修改时间等基本信息。
              </Typography>
            </Paper>
          </Box>
        </Box>
      </div>

      <Footer />
    </div>
  )
}
