import { useEffect, useState, JSX } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  CompareArrows,
  ArrowBack,
  Add,
  Remove,
  Edit,
  Check,
  ExpandMore,
  ExpandLess,
  ErrorOutlined
} from '@mui/icons-material';
import {
  Box,
  Typography,
  Paper,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  IconButton,
  Chip,
  Collapse,
  Divider,
  Accordion,
  AccordionSummary,
  AccordionDetails
} from '@mui/material';
import Header from '../components/Header';
import Footer from '../components/Footer';
import LoadingPage from './LoadingPage';
import DiffViewer from '../components/DiffViewer';
import type { CompareResponse } from '../models/VersionDiff';
import ProjectRepository, { ProjectError } from '../repositories/ProjectRepository';
import styles from './../style/pages/Compare.module.css';

export default function Compare(): JSX.Element {
  const navigate = useNavigate()
  const params = useParams()
  const project = params.project ?? ''
  const versionOld = params.versionOld ?? ''
  const versionNew = params.versionNew ?? ''

  const [compareData, setCompareData] = useState<CompareResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedFiles, setExpandedFiles] = useState<Set<string>>(() => new Set())
  const [showUnchanged, setShowUnchanged] = useState<boolean>(false)

  document.title = `Compare | ${project} | docat`

  useEffect(() => {
    const loadCompareData = async () => {
      if (!project || !versionOld || !versionNew) {
        setError('缺少必要的参数')
        setLoading(false)
        return
      }

      try {
        setLoading(true)
        setError(null)
        const data = await ProjectRepository.compareProjectVersions(project, versionOld, versionNew)
        setCompareData(data)
      } catch (e) {
        console.error(e)
        if (e instanceof ProjectError) {
          setError(e.message)
        } else {
          setError('Failed to compare versions')
        }
      } finally {
        setLoading(false)
      }
    }

    loadCompareData()
  }, [project, versionOld, versionNew])

  const handleGoBack = (): void => {
    navigate(`/${project}/history`)
  }

  const handleToggleFile = (path: string): void => {
    const newExpanded = new Set(expandedFiles)
    if (newExpanded.has(path)) {
      newExpanded.delete(path)
    } else {
      newExpanded.add(path)
    }
    setExpandedFiles(newExpanded)
  }

  const toggleShowUnchanged = (): void => {
    setShowUnchanged(!showUnchanged)
  }

  if (loading) {
    return <LoadingPage />
  }

  const totalChanges = (compareData?.files_added.length ?? 0) + 
                       (compareData?.files_removed.length ?? 0) + 
                       (compareData?.files_modified.length ?? 0)

  return (
    <div className={styles.compare}>
      <Header />

      <div className={styles.compareContent}>
        <Box sx={{ width: { sm: '90%', md: '80%' }, maxWidth: '1400px', margin: '0 auto', padding: '24px' }}>
          <Box sx={{ display: 'flex', alignItems: 'center', marginBottom: '24px' }}>
            <IconButton onClick={handleGoBack} sx={{ marginRight: 2 }}>
              <ArrowBack />
            </IconButton>
            <Typography variant="h4" sx={{ display: 'flex', alignItems: 'center' }}>
              <CompareArrows sx={{ marginRight: 1 }} />
              版本对比 - {project}
            </Typography>
          </Box>

          {error && (
            <Paper sx={{ padding: 3, marginBottom: 3, backgroundColor: '#fff2f0' }}>
              <Box sx={{ display: 'flex', alignItems: 'center' }}>
                <ErrorOutlined color="error" sx={{ marginRight: 1 }} />
                <Typography color="error">{error}</Typography>
              </Box>
            </Paper>
          )}

          {compareData && (
            <>
              <Paper sx={{ padding: 2, marginBottom: 3 }}>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 2 }}>
                  <Typography variant="h6" sx={{ marginRight: 2 }}>
                    对比: <Chip label={versionOld} color="primary" sx={{ marginX: 1 }} />
                    <span style={{ margin: '0 8px' }}>→</span>
                    <Chip label={versionNew} color="secondary" sx={{ marginX: 1 }} />
                  </Typography>
                </Box>

                <Divider sx={{ marginY: 2 }} />

                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2 }}>
                  {compareData.files_added.length > 0 && (
                    <Chip
                      icon={<Add sx={{ color: 'rgb(46, 160, 67)' }} />}
                      label={`${compareData.files_added.length} 个文件新增`}
                      color="success"
                      variant="outlined"
                    />
                  )}
                  {compareData.files_removed.length > 0 && (
                    <Chip
                      icon={<Remove sx={{ color: 'rgb(248, 81, 73)' }} />}
                      label={`${compareData.files_removed.length} 个文件删除`}
                      color="error"
                      variant="outlined"
                    />
                  )}
                  {compareData.files_modified.length > 0 && (
                    <Chip
                      icon={<Edit sx={{ color: 'rgb(250, 173, 20)' }} />}
                      label={`${compareData.files_modified.length} 个文件修改`}
                      color="warning"
                      variant="outlined"
                    />
                  )}
                  {compareData.files_unchanged.length > 0 && (
                    <Chip
                      icon={<Check sx={{ color: 'rgba(0, 0, 0, 0.54)' }} />}
                      label={`${compareData.files_unchanged.length} 个文件未修改`}
                      variant="outlined"
                      onClick={toggleShowUnchanged}
                      sx={{ cursor: 'pointer' }}
                    />
                  )}
                </Box>

                {totalChanges === 0 && (
                  <Typography variant="body1" sx={{ marginTop: 2, color: 'rgba(0, 0, 0, 0.54)' }}>
                    两个版本之间没有差异
                  </Typography>
                )}
              </Paper>

              {compareData.files_added.length > 0 && (
                <Accordion defaultExpanded sx={{ marginBottom: 1 }}>
                  <AccordionSummary expandIcon={<ExpandMore />}>
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <Add sx={{ marginRight: 1, color: 'rgb(46, 160, 67)' }} />
                      <Typography variant="h6">新增文件 ({compareData.files_added.length})</Typography>
                    </Box>
                  </AccordionSummary>
                  <AccordionDetails>
                    <List>
                      {compareData.files_added.map((path, index) => (
                        <ListItem key={path} divider={index < compareData.files_added.length - 1}>
                          <ListItemIcon>
                            <Add sx={{ color: 'rgb(46, 160, 67)' }} />
                          </ListItemIcon>
                          <ListItemText primary={path} />
                        </ListItem>
                      ))}
                    </List>
                  </AccordionDetails>
                </Accordion>
              )}

              {compareData.files_removed.length > 0 && (
                <Accordion defaultExpanded sx={{ marginBottom: 1 }}>
                  <AccordionSummary expandIcon={<ExpandMore />}>
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <Remove sx={{ marginRight: 1, color: 'rgb(248, 81, 73)' }} />
                      <Typography variant="h6">删除文件 ({compareData.files_removed.length})</Typography>
                    </Box>
                  </AccordionSummary>
                  <AccordionDetails>
                    <List>
                      {compareData.files_removed.map((path, index) => (
                        <ListItem key={path} divider={index < compareData.files_removed.length - 1}>
                          <ListItemIcon>
                            <Remove sx={{ color: 'rgb(248, 81, 73)' }} />
                          </ListItemIcon>
                          <ListItemText primary={path} />
                        </ListItem>
                      ))}
                    </List>
                  </AccordionDetails>
                </Accordion>
              )}

              {compareData.files_modified.length > 0 && (
                <Accordion defaultExpanded sx={{ marginBottom: 1 }}>
                  <AccordionSummary expandIcon={<ExpandMore />}>
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <Edit sx={{ marginRight: 1, color: 'rgb(250, 173, 20)' }} />
                      <Typography variant="h6">修改文件 ({compareData.files_modified.length})</Typography>
                    </Box>
                  </AccordionSummary>
                  <AccordionDetails>
                    <List>
                      {compareData.files_modified.map((fileDiff, index) => (
                        <div key={fileDiff.path}>
                          <ListItem
                            sx={{
                              cursor: 'pointer',
                              '&:hover': {
                                backgroundColor: 'rgba(0, 0, 0, 0.04)'
                              }
                            }}
                            onClick={() => handleToggleFile(fileDiff.path)}
                            divider={index < compareData.files_modified.length - 1 || expandedFiles.has(fileDiff.path)}
                          >
                            <ListItemIcon>
                              {expandedFiles.has(fileDiff.path) ? <ExpandLess /> : <ExpandMore />}
                            </ListItemIcon>
                            <ListItemText
                              primary={
                                <Box sx={{ display: 'flex', alignItems: 'center' }}>
                                  <Typography variant="subtitle1" sx={{ fontWeight: 500 }}>
                                    {fileDiff.path}
                                  </Typography>
                                  <Chip
                                    label={fileDiff.type === 'text' ? '文本文件' : '二进制文件'}
                                    size="small"
                                    color={fileDiff.type === 'text' ? 'primary' : 'default'}
                                    sx={{ marginLeft: 1 }}
                                  />
                                  {fileDiff.type === 'text' && fileDiff.text_diff && (
                                    <Box sx={{ marginLeft: 1 }}>
                                      <Chip
                                        label={`+${fileDiff.text_diff.added_lines}`}
                                        size="small"
                                        sx={{
                                          backgroundColor: 'rgba(46, 160, 67, 0.1)',
                                          color: 'rgb(46, 160, 67)',
                                          marginRight: 0.5
                                        }}
                                      />
                                      <Chip
                                        label={`-${fileDiff.text_diff.removed_lines}`}
                                        size="small"
                                        sx={{
                                          backgroundColor: 'rgba(248, 81, 73, 0.1)',
                                          color: 'rgb(248, 81, 73)'
                                        }}
                                      />
                                    </Box>
                                  )}
                                </Box>
                              }
                            />
                          </ListItem>
                          <Collapse in={expandedFiles.has(fileDiff.path)}>
                            <Box sx={{ padding: 2, backgroundColor: 'rgba(0, 0, 0, 0.02)' }}>
                              <DiffViewer
                                textDiff={fileDiff.text_diff}
                                binaryDiff={fileDiff.binary_diff}
                              />
                            </Box>
                          </Collapse>
                        </div>
                      ))}
                    </List>
                  </AccordionDetails>
                </Accordion>
              )}

              {showUnchanged && compareData.files_unchanged.length > 0 && (
                <Accordion sx={{ marginBottom: 1 }}>
                  <AccordionSummary expandIcon={<ExpandMore />}>
                    <Box sx={{ display: 'flex', alignItems: 'center' }}>
                      <Check sx={{ marginRight: 1, color: 'rgba(0, 0, 0, 0.54)' }} />
                      <Typography variant="h6">未修改文件 ({compareData.files_unchanged.length})</Typography>
                    </Box>
                  </AccordionSummary>
                  <AccordionDetails>
                    <List>
                      {compareData.files_unchanged.map((path, index) => (
                        <ListItem key={path} divider={index < compareData.files_unchanged.length - 1}>
                          <ListItemIcon>
                            <Check sx={{ color: 'rgba(0, 0, 0, 0.54)' }} />
                          </ListItemIcon>
                          <ListItemText primary={path} />
                        </ListItem>
                      ))}
                    </List>
                  </AccordionDetails>
                </Accordion>
              )}
            </>
          )}
        </Box>
      </div>

      <Footer />
    </div>
  )
}
