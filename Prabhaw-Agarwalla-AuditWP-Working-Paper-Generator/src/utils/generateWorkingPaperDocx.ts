import {
  AlignmentType,
  BorderStyle,
  Document,
  Footer,
  Header,
  Packer,
  PageBreak,
  PageNumber,
  Paragraph,
  ShadingType,
  Table,
  TableCell,
  TableLayoutType,
  TableRow,
  TextRun,
  VerticalAlign,
  WidthType,
} from 'docx';
import { AUDIT_GROUPS, formatDoneRemark } from '../data/auditProcedures';
import {
  AuditGroupId,
  AuditProcedureItem,
  ConclusionInfo,
  EntityInfo,
} from '../types/audit';

const NAVY = '1B365D';
const NAVY_MID = '254675';
const SUBHEADER_BG = 'D9E2EC';
const ZEBRA_BG = 'F4F7FA';
const WHITE = 'FFFFFF';
const BORDER_COLOR = 'CBD5E1';
const TEXT_DARK = '0F172A';
const TEXT_MUTED = '475569';
const GREEN_DONE = '15803D';
const SLATE_NA = '64748B';
const AMBER_CONF = 'B45309';

const FONT_FAMILY = 'Calibri';

const CELL_BORDERS = {
  top: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
  bottom: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
  left: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
  right: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
};

const NO_BORDERS = {
  top: { style: BorderStyle.NONE, size: 0, color: WHITE },
  bottom: { style: BorderStyle.NONE, size: 0, color: WHITE },
  left: { style: BorderStyle.NONE, size: 0, color: WHITE },
  right: { style: BorderStyle.NONE, size: 0, color: WHITE },
};

const CELL_MARGINS = {
  top: 90,
  bottom: 90,
  left: 120,
  right: 120,
};

function txt(
  text: string,
  options: {
    bold?: boolean;
    italics?: boolean;
    size?: number;
    color?: string;
  } = {},
): TextRun {
  return new TextRun({
    text,
    font: FONT_FAMILY,
    bold: options.bold ?? false,
    italics: options.italics ?? false,
    size: options.size ?? 18, // 9pt
    color: options.color ?? TEXT_DARK,
  });
}

function makeCell(
  children: Paragraph[],
  options: {
    widthPct?: number;
    shading?: string;
    colSpan?: number;
    borders?: typeof CELL_BORDERS;
    verticalAlign?: typeof VerticalAlign.TOP | typeof VerticalAlign.CENTER | typeof VerticalAlign.BOTTOM;
  } = {},
): TableCell {
  return new TableCell({
    children,
    columnSpan: options.colSpan,
    width: options.widthPct
      ? { size: options.widthPct, type: WidthType.PERCENTAGE }
      : undefined,
    shading: options.shading
      ? { type: ShadingType.CLEAR, color: 'auto', fill: options.shading }
      : undefined,
    borders: options.borders ?? CELL_BORDERS,
    margins: CELL_MARGINS,
    verticalAlign: options.verticalAlign ?? VerticalAlign.CENTER,
  });
}

function makeHeaderBannerRow(title: string, colSpan: number): TableRow {
  return new TableRow({
    cantSplit: true,
    children: [
      makeCell(
        [
          new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { before: 40, after: 40 },
            children: [txt(title, { bold: true, size: 22, color: WHITE })],
          }),
        ],
        {
          colSpan,
          widthPct: 100,
          shading: NAVY,
        },
      ),
    ],
  });
}

function makeSubBannerRow(title: string, colSpan: number): TableRow {
  return new TableRow({
    cantSplit: true,
    children: [
      makeCell(
        [
          new Paragraph({
            spacing: { before: 20, after: 20 },
            children: [txt(title, { bold: true, size: 19, color: WHITE })],
          }),
        ],
        {
          colSpan,
          widthPct: 100,
          shading: NAVY_MID,
        },
      ),
    ],
  });
}

function makeKeyValueRow(label: string, value: string): TableRow {
  return new TableRow({
    cantSplit: true,
    children: [
      makeCell(
        [
          new Paragraph({
            children: [txt(label, { bold: true, size: 18, color: TEXT_DARK })],
          }),
        ],
        { widthPct: 36, shading: ZEBRA_BG },
      ),
      makeCell(
        [
          new Paragraph({
            children: [
              txt(value.trim() || '—', {
                size: 18,
                color: value.trim() ? TEXT_DARK : TEXT_MUTED,
              }),
            ],
          }),
        ],
        { widthPct: 64, shading: WHITE },
      ),
    ],
  });
}

function makeFourColRow(
  l1: string,
  v1: string,
  l2: string,
  v2: string,
): TableRow {
  return new TableRow({
    cantSplit: true,
    children: [
      makeCell(
        [new Paragraph({ children: [txt(l1, { bold: true, size: 18 })] })],
        { widthPct: 24, shading: ZEBRA_BG },
      ),
      makeCell(
        [
          new Paragraph({
            children: [
              txt(v1.trim() || '—', {
                size: 18,
                color: v1.trim() ? TEXT_DARK : TEXT_MUTED,
              }),
            ],
          }),
        ],
        { widthPct: 26, shading: WHITE },
      ),
      makeCell(
        [new Paragraph({ children: [txt(l2, { bold: true, size: 18 })] })],
        { widthPct: 24, shading: ZEBRA_BG },
      ),
      makeCell(
        [
          new Paragraph({
            children: [
              txt(v2.trim() || '—', {
                size: 18,
                color: v2.trim() ? TEXT_DARK : TEXT_MUTED,
              }),
            ],
          }),
        ],
        { widthPct: 26, shading: WHITE },
      ),
    ],
  });
}

function buildRunningHeader(firmName: string): Header {
  const cleanFirm = (firmName || 'AUDIT FIRM').toUpperCase();
  return new Header({
    children: [
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        layout: TableLayoutType.FIXED,
        rows: [
          new TableRow({
            children: [
              new TableCell({
                width: { size: 75, type: WidthType.PERCENTAGE },
                borders: {
                  ...NO_BORDERS,
                  bottom: { style: BorderStyle.SINGLE, size: 6, color: NAVY },
                },
                margins: { top: 0, bottom: 80, left: 0, right: 0 },
                children: [
                  new Paragraph({
                    children: [
                      txt(`${cleanFirm} `, {
                        bold: true,
                        size: 17,
                        color: NAVY,
                      }),
                      txt('AUDIT WORKING PAPER', {
                        size: 17,
                        color: TEXT_MUTED,
                      }),
                    ],
                  }),
                ],
              }),
              new TableCell({
                width: { size: 25, type: WidthType.PERCENTAGE },
                borders: {
                  ...NO_BORDERS,
                  bottom: { style: BorderStyle.SINGLE, size: 6, color: NAVY },
                },
                margins: { top: 0, bottom: 80, left: 0, right: 0 },
                children: [
                  new Paragraph({
                    alignment: AlignmentType.RIGHT,
                    children: [
                      txt('CONFIDENTIAL', {
                        bold: true,
                        size: 17,
                        color: AMBER_CONF,
                      }),
                    ],
                  }),
                ],
              }),
            ],
          }),
        ],
      }),
    ],
  });
}

function buildRunningFooter(): Footer {
  return new Footer({
    children: [
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        layout: TableLayoutType.FIXED,
        rows: [
          new TableRow({
            children: [
              new TableCell({
                width: { size: 70, type: WidthType.PERCENTAGE },
                borders: {
                  ...NO_BORDERS,
                  top: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
                },
                margins: { top: 80, bottom: 0, left: 0, right: 0 },
                children: [
                  new Paragraph({
                    children: [
                      txt('For Internal Audit Use Only — Do Not Circulate', {
                        italics: true,
                        size: 16,
                        color: TEXT_MUTED,
                      }),
                    ],
                  }),
                ],
              }),
              new TableCell({
                width: { size: 30, type: WidthType.PERCENTAGE },
                borders: {
                  ...NO_BORDERS,
                  top: { style: BorderStyle.SINGLE, size: 4, color: BORDER_COLOR },
                },
                margins: { top: 80, bottom: 0, left: 0, right: 0 },
                children: [
                  new Paragraph({
                    alignment: AlignmentType.RIGHT,
                    children: [
                      txt('Page ', { size: 16, color: TEXT_MUTED }),
                      new TextRun({
                        children: [PageNumber.CURRENT],
                        font: FONT_FAMILY,
                        size: 16,
                        color: TEXT_MUTED,
                      }),
                      txt(' of ', { size: 16, color: TEXT_MUTED }),
                      new TextRun({
                        children: [PageNumber.TOTAL_PAGES],
                        font: FONT_FAMILY,
                        size: 16,
                        color: TEXT_MUTED,
                      }),
                    ],
                  }),
                ],
              }),
            ],
          }),
        ],
      }),
    ],
  });
}

function buildPartATable(
  entity: EntityInfo,
  teamMembers: string[],
): (Paragraph | Table)[] {
  const detailsTable = new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    rows: [
      makeHeaderBannerRow('PART A — ENTITY INFORMATION', 2),
      makeSubBannerRow('1. ENGAGEMENT DETAILS', 2),
      makeKeyValueRow('Name of Entity', entity.entityName),
      makeKeyValueRow('Type of Entity (Pvt Ltd / LLP / Firm / Trust / NGO)', entity.entityType),
      makeKeyValueRow('Registered Address', entity.registeredAddress),
      makeKeyValueRow('PAN / TAN', entity.panTan),
      makeKeyValueRow('CIN / LLPIN / Registration No.', entity.cinLlpin),
      makeKeyValueRow('Financial Year Under Audit', entity.financialYear),
      makeKeyValueRow('Audit Firm Name', entity.auditFirmName),
      makeKeyValueRow('Engagement Partner', entity.engagementPartner),
      makeKeyValueRow('Team Members (Staff Assigned)', teamMembers.join(', ')),
      makeKeyValueRow('Type of Audit (Statutory / Tax / Internal / Other)', entity.auditType),
      makeKeyValueRow('Applicable Reporting Framework (Ind AS / AS / IGAAP / Other)', entity.reportingFramework),
    ],
  });

  const datesTable = new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    rows: [
      makeSubBannerRow('2. KEY DATES', 4),
      makeFourColRow(
        'Date of Appointment Letter',
        entity.appointmentLetterDate,
        'Date of Audit Commencement',
        entity.commencementDate,
      ),
      makeFourColRow(
        'Target Report Date',
        entity.targetReportDate,
        'Actual Report Date',
        entity.actualReportDate,
      ),
      makeFourColRow(
        'Board Meeting Date (Approval of FS)',
        entity.boardMeetingDate,
        'AGM / Signing Date',
        entity.agmSigningDate,
      ),
    ],
  });

  const financialTable = new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    rows: [
      makeSubBannerRow('3. FINANCIAL HIGHLIGHTS (Current Year)', 4),
      makeFourColRow(
        'Total Revenue / Turnover',
        entity.totalRevenue,
        'Net Profit / (Loss)',
        entity.netProfitLoss,
      ),
      makeFourColRow(
        'Total Assets',
        entity.totalAssets,
        'Net Worth',
        entity.netWorth,
      ),
      makeFourColRow(
        'Overall Materiality',
        entity.overallMateriality,
        'Performance Materiality',
        entity.performanceMateriality,
      ),
      makeFourColRow(
        'Clearly Trivial Threshold',
        entity.clearlyTrivialThreshold,
        'Prior Year Comparatives Available?',
        entity.priorYearComparatives,
      ),
    ],
  });

  const signOffTable = new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    rows: [
      makeSubBannerRow('4. SIGN-OFF & REVIEW', 4),
      makeFourColRow(
        'Prepared By',
        entity.preparedBy,
        'Date of Preparation',
        entity.dateOfPreparation,
      ),
      makeFourColRow(
        'Reviewed By (Senior / Manager)',
        entity.reviewedBy,
        'Date of Review',
        entity.dateOfReview,
      ),
      makeFourColRow(
        'Approved By (Partner)',
        entity.approvedBy,
        'Date of Approval',
        entity.dateOfApproval,
      ),
      new TableRow({
        cantSplit: true,
        children: [
          makeCell(
            [
              new Paragraph({
                children: [txt('Remarks / Special Notes', { bold: true, size: 18 })],
              }),
            ],
            { widthPct: 24, shading: ZEBRA_BG },
          ),
          makeCell(
            [
              new Paragraph({
                children: [
                  txt(entity.specialNotes.trim() || '—', {
                    size: 18,
                    color: entity.specialNotes.trim() ? TEXT_DARK : TEXT_MUTED,
                  }),
                ],
              }),
            ],
            { colSpan: 3, widthPct: 76, shading: WHITE },
          ),
        ],
      }),
    ],
  });

  return [
    detailsTable,
    new Paragraph({ spacing: { before: 120, after: 0 } }),
    datesTable,
    new Paragraph({ spacing: { before: 120, after: 0 } }),
    financialTable,
    new Paragraph({ spacing: { before: 120, after: 0 } }),
    signOffTable,
  ];
}

function buildGroupTable(
  groupId: AuditGroupId,
  groupLabel: string,
  items: AuditProcedureItem[],
): (Paragraph | Table)[] {
  const groupItems = items.filter((item) => item.group === groupId);
  if (groupItems.length === 0) return [];

  const doneCount = groupItems.filter((i) => i.status === 'Done').length;
  const naCount = groupItems.filter((i) => i.status === 'NA').length;
  const pendingCount = groupItems.length - doneCount - naCount;

  // Preserve order of partTitle -> subsection
  const partMap = new Map<string, Map<string, AuditProcedureItem[]>>();
  for (const item of groupItems) {
    if (!partMap.has(item.partTitle)) {
      partMap.set(item.partTitle, new Map());
    }
    const subMap = partMap.get(item.partTitle)!;
    if (!subMap.has(item.subsection)) {
      subMap.set(item.subsection, []);
    }
    subMap.get(item.subsection)!.push(item);
  }

  const elements: (Paragraph | Table)[] = [
    new Paragraph({
      spacing: { before: 240, after: 80 },
      keepNext: true,
      children: [
        txt(`PART B — ${groupLabel.toUpperCase()}`, {
          bold: true,
          size: 24,
          color: NAVY,
        }),
        txt(
          `   (${doneCount} Done · ${naCount} NA · ${pendingCount} Pending)`,
          { size: 18, color: TEXT_MUTED },
        ),
      ],
    }),
  ];

  for (const [partTitle, subMap] of partMap.entries()) {
    const rows: TableRow[] = [
      // Part title header banner
      new TableRow({
        tableHeader: true,
        cantSplit: true,
        children: [
          makeCell(
            [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                spacing: { before: 30, after: 30 },
                children: [txt(partTitle, { bold: true, size: 20, color: WHITE })],
              }),
            ],
            { colSpan: 5, widthPct: 100, shading: NAVY },
          ),
        ],
      }),
      // Column headings
      new TableRow({
        tableHeader: true,
        cantSplit: true,
        children: [
          makeCell(
            [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                children: [txt('S.No', { bold: true, size: 17, color: WHITE })],
              }),
            ],
            { widthPct: 7, shading: NAVY },
          ),
          makeCell(
            [
              new Paragraph({
                children: [
                  txt('Audit Procedure', { bold: true, size: 17, color: WHITE }),
                ],
              }),
            ],
            { widthPct: 36, shading: NAVY },
          ),
          makeCell(
            [
              new Paragraph({
                alignment: AlignmentType.CENTER,
                children: [txt('Status', { bold: true, size: 17, color: WHITE })],
              }),
            ],
            { widthPct: 9, shading: NAVY },
          ),
          makeCell(
            [
              new Paragraph({
                children: [
                  txt('Performed By', { bold: true, size: 17, color: WHITE }),
                ],
              }),
            ],
            { widthPct: 16, shading: NAVY },
          ),
          makeCell(
            [
              new Paragraph({
                children: [txt('Remarks', { bold: true, size: 17, color: WHITE })],
              }),
            ],
            { widthPct: 32, shading: NAVY },
          ),
        ],
      }),
    ];

    for (const [subsection, subItems] of subMap.entries()) {
      rows.push(
        new TableRow({
          cantSplit: true,
          children: [
            makeCell(
              [
                new Paragraph({
                  keepNext: true,
                  spacing: { before: 20, after: 20 },
                  children: [
                    txt(subsection, { bold: true, size: 18, color: NAVY }),
                  ],
                }),
              ],
              { colSpan: 5, widthPct: 100, shading: SUBHEADER_BG },
            ),
          ],
        }),
      );

      subItems.forEach((item, idx) => {
        const bg = idx % 2 === 1 ? ZEBRA_BG : WHITE;

        let statusText = 'Pending';
        let statusColor = TEXT_MUTED;
        if (item.status === 'Done') {
          statusText = 'Done';
          statusColor = GREEN_DONE;
        } else if (item.status === 'NA') {
          statusText = 'NA';
          statusColor = SLATE_NA;
        }

        const performedByText =
          item.status === 'Done' ? item.performedBy.trim() : '—';

        let remarkText = '—';
        if (item.status === 'Done') {
          remarkText = formatDoneRemark(item.performedBy, item.text);
        } else if (item.status === 'NA') {
          remarkText = item.customNote.trim()
            ? `Not Applicable — ${item.customNote.trim()}`
            : 'Not Applicable to this entity / engagement.';
        } else if (item.customNote.trim()) {
          remarkText = item.customNote.trim();
        }

        rows.push(
          new TableRow({
            cantSplit: true,
            children: [
              makeCell(
                [
                  new Paragraph({
                    alignment: AlignmentType.CENTER,
                    children: [txt(String(idx + 1), { size: 17, color: TEXT_DARK })],
                  }),
                ],
                { widthPct: 7, shading: bg },
              ),
              makeCell(
                [
                  new Paragraph({
                    children: [txt(item.text, { size: 17, color: TEXT_DARK })],
                  }),
                ],
                { widthPct: 36, shading: bg },
              ),
              makeCell(
                [
                  new Paragraph({
                    alignment: AlignmentType.CENTER,
                    children: [
                      txt(statusText, {
                        bold: item.status !== '',
                        size: 17,
                        color: statusColor,
                      }),
                    ],
                  }),
                ],
                { widthPct: 9, shading: bg },
              ),
              makeCell(
                [
                  new Paragraph({
                    children: [
                      txt(performedByText, {
                        bold: item.status === 'Done',
                        size: 17,
                        color:
                          item.status === 'Done' ? TEXT_DARK : TEXT_MUTED,
                      }),
                    ],
                  }),
                ],
                { widthPct: 16, shading: bg },
              ),
              makeCell(
                [
                  new Paragraph({
                    children: [
                      txt(remarkText, {
                        size: 17,
                        color:
                          item.status === 'Done'
                            ? TEXT_DARK
                            : item.status === 'NA'
                              ? SLATE_NA
                              : TEXT_MUTED,
                      }),
                    ],
                  }),
                ],
                { widthPct: 32, shading: bg },
              ),
            ],
          }),
        );
      });
    }

    elements.push(
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        layout: TableLayoutType.FIXED,
        rows,
      }),
      new Paragraph({ spacing: { before: 140, after: 0 } }),
    );
  }

  return elements;
}

function buildPartCTable(conclusion: ConclusionInfo): Table {
  const c1 =
    conclusion.overallConclusion === 'unmodified'
      ? '☑ Nothing adverse observed — Financial Statements give True & Fair view'
      : '☐ Nothing adverse observed — Financial Statements give True & Fair view';
  const c2 =
    conclusion.overallConclusion === 'modified'
      ? `☑ Modified Opinion — Refer Audit Report para no. ${conclusion.auditReportParaNo || '______'}`
      : `☐ Modified Opinion — Refer Audit Report para no. ${conclusion.auditReportParaNo || '______'}`;
  const c3 =
    conclusion.overallConclusion === 'qualified_adverse_disclaimer'
      ? `☑ Qualified / Adverse / Disclaimer — Refer Audit Memo AQM No. ${conclusion.aqmNo || '______'}`
      : `☐ Qualified / Adverse / Disclaimer — Refer Audit Memo AQM No. ${conclusion.aqmNo || '______'}`;

  const mrlDisplay = `${conclusion.mrlObtained === 'Yes' ? '☑' : '☐'} Yes   ${
    conclusion.mrlObtained === 'No' ? '☑' : '☐'
  } No   Date: ${conclusion.mrlDate || '_______________'}`;

  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    rows: [
      makeHeaderBannerRow('PART C — OVERALL CONCLUSION & SIGN-OFF', 2),
      new TableRow({
        cantSplit: true,
        children: [
          makeCell(
            [
              new Paragraph({
                children: [txt('Overall Audit Conclusion', { bold: true, size: 18 })],
              }),
            ],
            { widthPct: 34, shading: ZEBRA_BG },
          ),
          makeCell(
            [
              new Paragraph({
                spacing: { after: 60 },
                children: [
                  txt(c1, {
                    bold: conclusion.overallConclusion === 'unmodified',
                    size: 18,
                  }),
                ],
              }),
              new Paragraph({
                spacing: { after: 60 },
                children: [
                  txt(c2, {
                    bold: conclusion.overallConclusion === 'modified',
                    size: 18,
                  }),
                ],
              }),
              new Paragraph({
                children: [
                  txt(c3, {
                    bold:
                      conclusion.overallConclusion === 'qualified_adverse_disclaimer',
                    size: 18,
                  }),
                ],
              }),
            ],
            { widthPct: 66, shading: WHITE },
          ),
        ],
      }),
      makeKeyValueRow(
        'Key Observations / Audit Memos Raised',
        conclusion.keyObservations,
      ),
      makeKeyValueRow(
        'Outstanding Items / Pending Documents',
        conclusion.outstandingItems,
      ),
      makeKeyValueRow('Management Representation Letter Obtained?', mrlDisplay),
      makeKeyValueRow('Prepared By (Full Name)', conclusion.preparedBy),
      makeKeyValueRow('Reviewed By (Full Name)', conclusion.reviewedBy),
      makeKeyValueRow(
        'Approved By — Partner (Full Name)',
        conclusion.approvedByPartner,
      ),
      makeKeyValueRow('Date of Final Sign-Off', conclusion.dateOfFinalSignOff),
    ],
  });
}

export async function generateWorkingPaperDocx(params: {
  entity: EntityInfo;
  teamMembers: string[];
  procedures: AuditProcedureItem[];
  conclusion: ConclusionInfo;
}): Promise<Blob> {
  const { entity, teamMembers, procedures, conclusion } = params;

  const totalCount = procedures.length;
  const doneCount = procedures.filter((p) => p.status === 'Done').length;
  const naCount = procedures.filter((p) => p.status === 'NA').length;
  const pendingCount = totalCount - doneCount - naCount;

  const instructions = [
    'Fill PART A (Entity Information) first — one working paper per client per year.',
    'In PART B (Procedures), work section by section — Balance Sheet items first, then P&L, Compliance, and Other Audit Areas.',
    "For each procedure, mark Status (Done or NA) and record the team member in 'Performed By'.",
    'If a procedure is Not Applicable (NA) to this entity / engagement, mark NA (no team member required).',
    'For every Done procedure, Remarks confirm work performed and that no adverse findings were observed.',
    'For entities not covered under Ind AS (Partnership / Trust / LLP), skip Ind AS-specific steps and mark NA.',
    'Assertions legend: C=Completeness, A=Accuracy, E=Existence, RO=Rights & Obligations, CO=Cut-off, V=Valuation, PD=Presentation & Disclosure, Cl=Classification, O=Occurrence.',
    'Complete PART C (Overall Conclusion) only after ALL procedures are done and reviewed.',
    'This document is CONFIDENTIAL — do not share outside the audit team without Partner approval.',
  ];

  const doc = new Document({
    creator: entity.auditFirmName || 'AuditWP',
    title: `Audit Working Paper — ${entity.entityName || 'Client Engagement'}`,
    description: 'Structured Audit Working Paper generated via AuditWP',
    sections: [
      {
        properties: {
          page: {
            size: { width: 11906, height: 16838 }, // A4
            margin: {
              top: 1080,
              bottom: 1080,
              left: 860,
              right: 860,
              header: 540,
              footer: 540,
            },
          },
        },
        headers: {
          default: buildRunningHeader(entity.auditFirmName),
        },
        footers: {
          default: buildRunningFooter(),
        },
        children: [
          // COVER / TITLE BLOCK
          new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { before: 240, after: 80 },
            children: [
              txt('AUDIT WORKING PAPER', {
                bold: true,
                size: 40,
                color: NAVY,
              }),
            ],
          }),
          new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { after: 60 },
            children: [
              txt(
                entity.auditFirmName || 'ABC & Associates — Chartered Accountants',
                {
                  bold: true,
                  size: 24,
                  color: NAVY_MID,
                },
              ),
            ],
          }),
          ...(entity.firmLocations
            ? [
                new Paragraph({
                  alignment: AlignmentType.CENTER,
                  spacing: { after: 140 },
                  children: [
                    txt(entity.firmLocations, {
                      italics: true,
                      size: 19,
                      color: TEXT_MUTED,
                    }),
                  ],
                }),
              ]
            : []),
          new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { after: 40 },
            children: [
              txt(
                'Covers: Companies (Ind AS & AS/IGAAP) | LLP / Partnership | Trust / NGO / Section 8',
                { italics: true, size: 18, color: TEXT_MUTED },
              ),
            ],
          }),
          new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { after: 220 },
            children: [
              txt(
                'Prepared as per ICAI Guidance | AICA Best Practices | SAs 300–720',
                { italics: true, size: 18, color: TEXT_MUTED },
              ),
            ],
          }),

          // ENGAGEMENT SUMMARY BOX
          new Table({
            width: { size: 100, type: WidthType.PERCENTAGE },
            layout: TableLayoutType.FIXED,
            rows: [
              makeHeaderBannerRow('ENGAGEMENT & WORKING PAPER SUMMARY', 4),
              makeFourColRow(
                'Client / Entity',
                entity.entityName || 'Not Specified',
                'Financial Year',
                entity.financialYear || 'Not Specified',
              ),
              makeFourColRow(
                'Audit Type',
                entity.auditType || 'Statutory',
                'Reporting Framework',
                entity.reportingFramework || 'Ind AS',
              ),
              makeFourColRow(
                'Total Procedures',
                String(totalCount),
                'Marked Done',
                String(doneCount),
              ),
              makeFourColRow(
                'Marked NA',
                String(naCount),
                'Pending / Unmarked',
                String(pendingCount),
              ),
              new TableRow({
                cantSplit: true,
                children: [
                  makeCell(
                    [
                      new Paragraph({
                        children: [
                          txt('Audit Team Members', { bold: true, size: 18 }),
                        ],
                      }),
                    ],
                    { widthPct: 24, shading: ZEBRA_BG },
                  ),
                  makeCell(
                    [
                      new Paragraph({
                        children: [
                          txt(
                            teamMembers.length > 0
                              ? teamMembers.join(', ')
                              : 'None specified',
                            { size: 18 },
                          ),
                        ],
                      }),
                    ],
                    { colSpan: 3, widthPct: 76, shading: WHITE },
                  ),
                ],
              }),
            ],
          }),

          new Paragraph({
            spacing: { before: 240, after: 100 },
            children: [
              txt('HOW TO USE THIS WORKING PAPER', {
                bold: true,
                size: 22,
                color: NAVY,
              }),
            ],
          }),
          ...instructions.map(
            (line, i) =>
              new Paragraph({
                spacing: { after: 70 },
                children: [
                  txt(`${i + 1}. `, { bold: true, size: 18, color: NAVY }),
                  txt(line, { size: 18, color: TEXT_DARK }),
                ],
              }),
          ),

          // PAGE BREAK -> PART A
          new Paragraph({ children: [new PageBreak()] }),
          ...buildPartATable(entity, teamMembers),

          // PAGE BREAK -> PART B (4 GROUPS)
          new Paragraph({ children: [new PageBreak()] }),
          ...AUDIT_GROUPS.flatMap((group) =>
            buildGroupTable(group.id, group.label, procedures),
          ),

          // PAGE BREAK -> PART C
          new Paragraph({ children: [new PageBreak()] }),
          buildPartCTable(conclusion),
        ],
      },
    ],
  });

  return Packer.toBlob(doc);
}
