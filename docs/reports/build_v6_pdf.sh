#!/usr/bin/env bash
# Build the SmartBell final-year report (v6) PDF from Markdown.
#
# Requirements:
#   - pandoc (>= 3.1)
#   - a TeX distribution with xelatex and the packages: fontspec, setspace,
#     titlesec, caption, booktabs, longtable, graphicx, float (texlive-xetex +
#     texlive-collection-latexrecommended + texlive-collection-fontsrecommended)
#   - the TeX Gyre Termes font (Times New Roman metric-compatible), shipped with
#     texlive-collection-fontsrecommended
#
# Usage:  bash build_v6_pdf.sh
#
# Output: GROUP_13_FINAL_YEAR_REPORT_v6.pdf
#
# Styling notes:
#   - documentclass=report + secnumdepth=0 => chapters are numbered (so figures
#     and tables number per chapter, e.g. Figure 4.2, Table 3.1) while sections
#     keep their manually written numbers (e.g. "3.5 Phase breakdown").
#   - Font: TeX Gyre Termes (Times New Roman metric), 12 pt, 1.5 line spacing
#     (set in inc.tex). All images live in figs/.
set -euo pipefail
cd "$(dirname "$0")"

pandoc GROUP_13_FINAL_YEAR_REPORT_v6.md \
  -o GROUP_13_FINAL_YEAR_REPORT_v6.pdf \
  --pdf-engine=xelatex \
  --resource-path=.:figs \
  --top-level-division=chapter --number-sections -V secnumdepth=0 \
  -V documentclass=report -V fontsize=12pt -V papersize=a4 \
  -V geometry:margin=1in \
  --include-in-header=inc.tex

echo "Wrote GROUP_13_FINAL_YEAR_REPORT_v6.pdf"
