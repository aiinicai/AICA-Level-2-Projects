# Acceptance gates
Use synthetic fixtures only. Record commands, environment, actual pass/fail and skipped tests. No claimed pass without execution.
- Same original PAN/TAN/name across TXT/JSON/PDF maps to same replacement; overlapping replacements do not cascade.
- Source hashes unchanged; existing destinations protected; failed processing does not publish output.
- JSON keys/types and TXT/CSV delimiters preserved; unknown schema flagged. XLSX opens in Excel 2019 (local Windows verification required); no hidden original content copied.
- Decimal financial transformations preserve cross-source totals, signs and reversals; rounding discrepancies flagged; identifiers and dates not accidentally transformed.
- PDF searchable original strings removed, replacements extractable, multiple occurrences/pages handled, output reopened and verified; password correct/incorrect cases; metadata/attachments/forms/hidden content removed or blocked; scanned/image-only input blocked; unsupported layout flagged. Check synthetic secrets in decoded content and metadata, not merely raw bytes. Residual scanning is not proof of anonymity.
- Reports and errors contain no original identifiers, passwords, mappings or sensitive filenames. No network use. Human review mandatory.
- End-to-end batch using synthetic related TXT/JSON/PDF; verify shared mapping and output reconciliation. Windows packaging and local real-format validation remain separate gates.
