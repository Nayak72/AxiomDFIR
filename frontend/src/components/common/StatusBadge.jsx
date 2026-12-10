import React from 'react';
import { label } from '../../utils/format.js';

const TONE_MAP = {
  VERIFIED: 'success',
  HASH_MISMATCH: 'danger',
  MISSING: 'danger',
  READ_ERROR: 'danger',
  READY_FOR_REVIEW: 'success',
  QUALIFIED_REVIEW_READY: 'warning',
  PENDING_CORROBORATION: 'warning',
  ADDITIONAL_EVIDENCE_REQUIRED: 'info',
  INCONCLUSIVE: 'warning',
  NOT_STARTED: 'default',
  directly_relevant: 'accent',
  contextually_relevant: 'info',
  background: 'default',
  success: 'success',
  warning: 'warning',
  danger: 'danger',
  info: 'info',
  accent: 'accent',
  default: 'default',
};

export function StatusBadge({ value, text, tone }) {
  const resolvedTone = tone || TONE_MAP[value] || 'default';
  const cls = resolvedTone === 'default' ? 'badge' : `badge badge-${resolvedTone}`;
  return <span className={cls}>{text || label(value)}</span>;
}
