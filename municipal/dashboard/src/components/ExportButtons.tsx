import { FileSpreadsheet, LoaderCircle, Printer } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { ComplaintFilters } from '../api/complaints'
import { useWards } from '../hooks/useWards'
import { complaintsCsv, downloadCsv, exportFilename, fetchAllComplaints } from '../lib/exportCsv'
import { useToast } from './toast/toastContext'

const BUTTON =
  'flex items-center gap-1.5 rounded-lg bg-surface px-3 py-2 text-xs font-medium text-muted shadow-sm hover:text-text disabled:opacity-60'

/**
 * "Download Excel" (the complaints matching `filters`, every page) and "Print / PDF"
 * (the browser's print dialog; the layout hides menus when printing).
 */
export function ExportButtons({
  filters,
  prefix = 'complaints',
  excel = true,
}: {
  filters?: ComplaintFilters
  prefix?: string
  excel?: boolean
}) {
  const { t } = useTranslation()
  const toast = useToast()
  const { byId: wards } = useWards()
  const [busy, setBusy] = useState(false)

  async function downloadExcel() {
    setBusy(true)
    try {
      const rows = await fetchAllComplaints({ ...filters, page: undefined, page_size: undefined })
      downloadCsv(exportFilename(prefix), complaintsCsv(rows, wards, t))
      toast.show({ title: t('export.done', { count: rows.length }) })
    } catch {
      toast.show({ title: t('export.failed') })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex gap-2 print:hidden">
      {excel && (
        <button type="button" onClick={downloadExcel} disabled={busy} className={BUTTON}>
          {busy ? (
            <LoaderCircle size={14} className="animate-spin" aria-hidden />
          ) : (
            <FileSpreadsheet size={14} aria-hidden />
          )}
          {busy ? t('export.preparing') : t('export.excel')}
        </button>
      )}
      <button type="button" onClick={() => window.print()} className={BUTTON}>
        <Printer size={14} aria-hidden />
        {t('export.pdf')}
      </button>
    </div>
  )
}
