# User guide – MCB Office AI Assistant

## A. One-time setup (Partner)

1. Sign in to MCB Office as a Partner and open **Claude Connector** in the side menu.
2. Under **What Claude may open**, tick the document categories and clients Claude must **never** see.
3. Under **Office data and work**, choose:
   - Claude may read office data (clients, tasks, compliance, billing)
   - Claude may run read-only reports
   - Allow Claude to create bills, record fee receipts and create / update tasks (off by default)
   - Allow Claude to send emails to clients (off by default)
4. Click **Save**.
5. In Claude: **Settings → Connectors → Add custom connector**. Name: `MCB Office`. URL: `https://<your-office-domain>/mcp`. Click **Add**, then **Connect**.
6. The MCB sign-in page opens. Sign in as Partner and click **Allow Claude**.

## B. Everyday use – example requests

| You type in Claude | What happens |
|---|---|
| List documents of client X for FY 2025-26 | List with references D12, D15 … |
| Open D12 | Claude reads the document and gives a 15-minute download link |
| Contact details of client X | Mobile, email, address, PAN, GSTIN |
| Which clients owe fees for more than 90 days? | Client-wise outstanding with ageing |
| Overdue tasks of all staff | Task list with due dates and assignees |
| Raise a bill on client X for tax audit fee Rs 25,000 plus GST | Preview of the invoice → you say yes → bill saved with the next number |
| Received Rs 15,000 from client X by NEFT, UTR 123 | Preview of receipt allocation → yes → receipts saved |
| Send client X a payment reminder | Full email shown → yes → sent from the firm mailbox |
| Ask client X to send November GST documents | Email drafted and shown → yes → sent |
| Create a task for Rina: GSTR-3B of client X, due 20th | Preview → yes → task created, Rina notified |

## C. Rules to remember

- Claude never saves or sends anything without your "yes" to the preview.
- Nothing can be deleted through Claude.
- Every action appears in **Audit Log** with "(by Claude connector)", and in the access list on the Claude Connector page.
- To stop everything at once: untick **Connector switched on**, or switch off the key, on the Claude Connector page.
