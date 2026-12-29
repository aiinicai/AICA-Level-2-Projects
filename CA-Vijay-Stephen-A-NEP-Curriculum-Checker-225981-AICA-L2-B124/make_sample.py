"""Creates a FICTITIOUS sample curriculum with deliberate gaps, for the demo."""
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

s = getSampleStyleSheet()
groups = [  # category, prefix, number of courses, credits
    ("Major", "BCM", ["Financial Accounting", "Business Law", "Corporate Accounting", "Cost Accounting",
     "Income Tax Law", "Auditing", "Management Accounting", "Financial Management", "Goods and Services Tax",
     "Company Law", "Banking Theory", "Business Statistics", "Marketing Management", "Entrepreneurship",
     "Financial Markets"], 4),
    ("Minor", "ECO", ["Microeconomics", "Macroeconomics", "Indian Economy", "Public Finance",
     "International Economics", "Monetary Economics"], 4),
    ("Multidisciplinary", "MDC", ["Basics of Psychology", "Everyday Science", "Media Studies"], 3),
    ("AEC", "AEC", ["English Communication I", "English Communication II", "Tamil Literature I",
     "Tamil Literature II"], 2),
    ("SEC", "SEC", ["Spreadsheet Skills", "Elective I"], 3),
    ("VAC", "VAC", ["Environmental Studies", "Constitutional Values", "Health and Wellness"], 2),
    ("Internship", "INT", ["Summer Internship"], 2),
]
story = [Paragraph("Sunrise Demo College (Autonomous)", s["Title"]),
         Paragraph("FICTITIOUS SAMPLE FOR DEMONSTRATION ONLY", s["Heading3"]),
         Paragraph("B.Com Undergraduate Curriculum. Contact: Dr. A. Kumar, hod@sunrisedemo.ac.in, 98765 43210", s["BodyText"]),
         Paragraph("Programme Outcomes: PO1 Commerce knowledge. PO2 Analytical ability. PO3 Ethics.", s["BodyText"]),
         Spacer(1, 10)]
rows, details = [["Course Code", "Course Title", "Category", "Credits"]], []
n = 0
for category, prefix, titles, credits in groups:
    for i, title in enumerate(titles, 1):
        code = f"{prefix}{100 + i}"
        rows.append([code, title, category, str(credits)])
        parts = [f"Course Code: {code}", f"Title: {title}    Credits: {credits}"]
        if n % 9 != 8:
            parts.append(f"Learning Objectives: To introduce the concepts of {title}.")
        if n % 5 != 3 and n % 9 != 8:
            parts.append(f"Course Outcomes: CO1 Explain and apply the basics of {title}.")
        if n % 7 != 5:
            parts.append(f"Text Books: Standard textbook on {title}.")
        if n % 4 != 2 and n % 7 != 5:
            parts.append("Reference Books and e-Resources: SWAYAM / NPTEL modules.")
        details += [Paragraph(x, s["BodyText"]) for x in parts] + [Spacer(1, 10)]
        n += 1
story.append(Table(rows, style=[("GRID", (0, 0), (-1, -1), 0.5, colors.grey)], repeatRows=1))
story += [Spacer(1, 12), Paragraph("Syllabus", s["Heading2"])] + details
SimpleDocTemplate("sample_data/sample_ug_curriculum.pdf").build(story)
print("Sample created: sample_data/sample_ug_curriculum.pdf")
