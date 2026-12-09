#!/usr/bin/env bash
# 四城 PMS 评分公式文档下载脚本（2026-10-17 实测可用链接归档）
# 用法：bash download_pms_docs.sh
# 网络：国际站点需本机代理；部分站点反爬，curl 失败时用浏览器会话（web-access CDP）兜底，见注释。
set -u
PROXY="http://127.0.0.1:7897"
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')), 'data', 'raw', 'pms_docs'

mkdir -p "$BASE"/{sf,nyc,seattle,pgh}

dl() { # dl <url> <outfile>
  curl -L -k -m 300 -A "$UA" -x "$PROXY" "$1" -o "$2"
  if head -c 8 "$2" | od -An -c | grep -q "P D F"; then echo "OK  $2"; else echo "FAIL(head) $2 ($(wc -c < "$2") bytes)"; fi
}

# ---- SF ----
dl "https://www.sfcta.org/sites/default/files/2023-07/SFCTA_Board_Prop%20L%205YPP%20Round%201%20ENCLOSURE_2023-07-11.pdf" \
   "$BASE/sf/SFCTA_Board_PropL_5YPP_Round1_ENCLOSURE_2023-07-11.pdf"
dl "https://www.sfcta.org/sites/default/files/2023-06/SFCTA_Board_2023%205YPP%20Guidance%20MEMO_2023-06-27.pdf" \
   "$BASE/sf/SFCTA_Board_2023_5YPP_Guidance_MEMO_2023-06-27.pdf"
dl "https://www.sfcta.org/sites/default/files/content/Executive/Meetings/board/2018/10-Oct-23/ep_34_35_draft_2019_draft_final_for_board_.pdf" \
   "$BASE/sf/SFCTA_2019_5YPP_Draft_EP34_35_Board_2018-10-23.pdf"
dl "https://www.sfcta.org/sites/default/files/2023-07/SFCTA_Board_Prop%20L%205YPP%20Round%201%20PRESENTATION_2023-07-11_0.pdf" \
   "$BASE/sf/SFCTA_Board_PropL_5YPP_Round1_PRESENTATION_2023-07-11.pdf"
dl "https://sfpublicworks.org/sites/default/files/Item%205_PWC%20Capital%20Project%20Update%20Paving%20Sunset%2060%20and%2061%202024-11-8.pdf" \
   "$BASE/sf/SFPW_PWC_Paving_Update_Selection_Criteria_2024-11-08.pdf"
dl "https://www.sfcta.org/sites/default/files/2024-01/SFCTA_CAC_2023PropL5YPPENCLOSURE4_2024-01-24.pdf" \
   "$BASE/sf/SFCTA_CAC_2023PropL5YPP_ENCLOSURE4_2024-01-24.pdf"

# ---- NYC ----
# comptroller.nyc.gov 直链被 Incapsula 403（curl 与浏览器均被 challenge）。
# 可用替代：NYC Government Publications Portal（curl 可能 403，需真实浏览器会话下载）；
# 或 Wayback 快照（偶发 429，重试/降速即可；快照与 GPP 版逐字节一致，SHA-256 91dc07c721120f85b83bdab27f9182242e3975b677c03f55c714ac2ee38673d2）。
dl "https://a860-gpp.nyc.gov/downloads/bg257f63c?locale=en" "$BASE/nyc/MD06-054A.pdf" \
  || dl "https://web.archive.org/web/20161226230526if_/https://comptroller.nyc.gov/wp-content/uploads/documents/MD06_054A.pdf" \
         "$BASE/nyc/MD06-054A.pdf"

# ---- Seattle ----
dl "https://www.seattle.gov/documents/departments/sdot/about/documentlibrary/reports/sdot2015screportfinal12-7-2015.pdf" \
   "$BASE/seattle/sdot2015screportfinal12-7-2015.pdf"
dl "https://www.tam-portal.com/wp-content/uploads/sites/12/2015/09/Seattle-DOT-AASHTO-Risk-Based-Pavement-Presentation-09-10-15.pdf" \
   "$BASE/seattle/Seattle-DOT-AASHTO-Risk-Based-Pavement-Presentation-09-10-15.pdf"
dl "https://www.seattle.gov/documents/departments/sdot/about/funding/levy-proposal-brochure052015.pdf" \
   "$BASE/seattle/levy-proposal-brochure052015.pdf"
dl "https://www.seattle.gov/documents/departments/sdot/about/documentlibrary/reports/amstatuscondrpt2020final.pdf" \
   "$BASE/seattle/amstatuscondrpt2020final.pdf"
dl "http://clerk.seattle.gov/~public/fnote/120788.pdf" \
   "$BASE/seattle/fnote120788_RacialEquityToolkit.pdf"
# 原链 2025 年已 404；Wayback 快照 20250911211525（archive.org 直连偶发反爬，必要时浏览器会话取）
dl "https://web.archive.org/web/20250911211525if_/https://www.seattle.gov/documents/Departments/SDOT/BoardsCommittees/LOC/6.%20Paving%20Spot%20Repair%20Program.pdf" \
   "$BASE/seattle/LOC_PavingSpotRepairProgram_May2023.pdf"

# ---- Pittsburgh ----
# pittsburghpa.gov 全站 Akamai 反爬：curl（含代理+UA）对 HTML/PDF 均返回 539B Access Denied。
# 下列链接 curl 可能失败，需 web-access CDP（用户 Chrome 后台 tab 同源 fetch）或 Jina 兜底。
dl "https://www.pittsburghpa.gov/files/assets/city/v/1/controller/documents/performance-audits/18831_domi_final_audit_w_es_and_toc.pdf" \
   "$BASE/pgh/18831_domi_final_audit_w_es_and_toc.pdf"
dl "https://web.archive.org/web/20120619100141if_/http://apps.pittsburghpa.gov/mayor/pavingPlan2012.pdf" \
   "$BASE/pgh/pavingPlan2012.pdf"
dl "https://www.pittsburghpa.gov/files/assets/city/v/1/controller/documents/performance-audits/jan_09_dpw_street_maintenance_performance_audit.pdf" \
   "$BASE/pgh/jan_09_dpw_street_maintenance_performance_audit.pdf"
dl "https://www.pittsburghpa.gov/files/assets/city/v/1/domi/documents/19279_2022_domi_budget_hearing_presentation.pdf" \
   "$BASE/pgh/19279_2022_domi_budget_hearing_presentation.pdf"
dl "https://www.pittsburghpa.gov/files/assets/city/v/1/domi/documents/16134_pgh_2070_exec_summary_10-15-21_web_final.pdf" \
   "$BASE/pgh/16134_pgh_2070_exec_summary_10-15-21_web_final.pdf"

echo "done. 摘录笔记：analysis/03_pms_audit_notes.md"
