#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export TITLE_DOCX="${TITLE_DOCX:-/Users/vydy131/Downloads/Курсовая_2026_зима/титульник КП Свистунов.docx}"

[[ -f "$TITLE_DOCX" ]] || {
  printf '[report] Файл первых листов не найден: %s\n' "$TITLE_DOCX" >&2
  exit 1
}

cd "$ROOT_DIR"
if [[ "$(uname -s)" == "Darwin" ]] && [[ -d "/Applications/Microsoft Word.app" ]]; then
  osascript -e 'tell application "Microsoft Word" to close every document saving yes'
fi
uv run --with python-docx --with docxcompose python docs/report/build_report.py

if [[ "${SKIP_PDF:-false}" == "true" ]]; then
  printf '[report] DOCX готов: docs/report/Transparent_Vote_Report.docx\n'
  exit 0
fi

if [[ "$(uname -s)" != "Darwin" ]] || [[ ! -d "/Applications/Microsoft Word.app" ]]; then
  printf '[report] DOCX готов. Для PDF и обновления полей откройте его в Microsoft Word.\n'
  exit 0
fi

osascript <<APPLESCRIPT
tell application "Microsoft Word"
  set sourceFile to POSIX file "$ROOT_DIR/docs/report/Transparent_Vote_Report.docx"
  open sourceFile
  set reportDocument to active document
  repeat with currentField in (get every field of reportDocument)
    update field currentField
  end repeat
  save reportDocument
  close reportDocument saving no
end tell
APPLESCRIPT

uv run --with python-docx --with docxcompose python docs/report/finalize_report.py

osascript <<APPLESCRIPT
tell application "Microsoft Word"
  set sourceFile to POSIX file "$ROOT_DIR/docs/report/Transparent_Vote_Report.docx"
  set targetFile to POSIX file "$ROOT_DIR/docs/report/Transparent_Vote_Report.pdf"
  open sourceFile
  set reportDocument to active document
  save as reportDocument file name targetFile file format format PDF
  close reportDocument saving no
end tell
APPLESCRIPT

printf '[report] DOCX и PDF обновлены.\n'
