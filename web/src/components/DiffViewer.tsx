import { JSX } from 'react'
import type { DiffSegment, TextFileDiff, BinaryFileDiff } from '../models/VersionDiff'
import styles from '../style/components/DiffViewer.module.css'

interface DiffViewerProps {
  textDiff?: TextFileDiff
  binaryDiff?: BinaryFileDiff
}

function formatLineNumber(num: number | null | undefined): string {
  if (num == null) {
    return ''
  }
  return num.toString()
}

function DiffLine({ segment }: { segment: DiffSegment }): JSX.Element {
  const className = segment.type === 'insert' 
    ? styles.lineInsert 
    : segment.type === 'delete' 
      ? styles.lineDelete 
      : styles.lineEqual

  return (
    <div className={`${styles.diffLine} ${className}`}>
      <span className={styles.lineNumberOld}>{formatLineNumber(segment.line_number_old)}</span>
      <span className={styles.lineNumberNew}>{formatLineNumber(segment.line_number_new)}</span>
      <span className={styles.lineContent}>{segment.content}</span>
    </div>
  )
}

function TextDiffViewer({ diff }: { diff: TextFileDiff }): JSX.Element {
  return (
    <div className={styles.textDiffContainer}>
      <div className={styles.diffHeader}>
        <span className={styles.diffSummary}>
          <span className={styles.added}>+{diff.added_lines} 新增</span>
          <span className={styles.removed}>-{diff.removed_lines} 删除</span>
        </span>
      </div>
      <div className={styles.diffContent}>
        {diff.segments.map((segment, index) => (
          <DiffLine key={index} segment={segment} />
        ))}
      </div>
    </div>
  )
}

function BinaryDiffViewer({ diff }: { diff: BinaryFileDiff }): JSX.Element {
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

  const formatDate = (date: Date): string => {
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    })
  }

  const sizeChange = diff.size_change
  const sizeChangeClass = sizeChange > 0 ? styles.sizeIncrease : sizeChange < 0 ? styles.sizeDecrease : styles.sizeUnchanged
  const sizeChangePrefix = sizeChange > 0 ? '+' : ''

  return (
    <div className={styles.binaryDiffContainer}>
      <div className={styles.binaryDiffHeader}>
        <span>二进制文件变更信息</span>
      </div>
      <div className={styles.binaryDiffContent}>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>文件路径：</span>
          <span className={styles.binaryDiffValue}>{diff.path}</span>
        </div>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>旧版本大小：</span>
          <span className={styles.binaryDiffValue}>{formatSize(diff.size_old)}</span>
        </div>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>新版本大小：</span>
          <span className={styles.binaryDiffValue}>{formatSize(diff.size_new)}</span>
        </div>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>大小变化：</span>
          <span className={`${styles.binaryDiffValue} ${sizeChangeClass}`}>
            {sizeChangePrefix}{formatSize(sizeChange)}
          </span>
        </div>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>旧版本修改时间：</span>
          <span className={styles.binaryDiffValue}>{formatDate(diff.last_modified_old)}</span>
        </div>
        <div className={styles.binaryDiffRow}>
          <span className={styles.binaryDiffLabel}>新版本修改时间：</span>
          <span className={styles.binaryDiffValue}>{formatDate(diff.last_modified_new)}</span>
        </div>
      </div>
    </div>
  )
}

export default function DiffViewer({ textDiff, binaryDiff }: DiffViewerProps): JSX.Element {
  if (textDiff) {
    return <TextDiffViewer diff={textDiff} />
  }

  if (binaryDiff) {
    return <BinaryDiffViewer diff={binaryDiff} />
  }

  return (
    <div className={styles.noDiff}>
      没有差异数据可显示
    </div>
  )
}
