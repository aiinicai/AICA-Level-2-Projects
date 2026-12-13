import "server-only";
import Anthropic from "@anthropic-ai/sdk";
import type {
  AIProvider,
  DocumentClassification,
  PriorityExplanation,
  PriorityInput,
  GstFilingReview,
  GstFilingReviewInput,
  ItrFilingReview,
  ItrFilingReviewInput,
} from "./provider";

const MODEL = "claude-haiku-4-5-20251001";

function getClient() {
  const apiKey = process.env.ANTHROPIC_API_KEY;
  if (!apiKey) {
    throw new Error(
      "ANTHROPIC_API_KEY is not set. AI features are unavailable until it's configured in .env.local."
    );
  }
  return new Anthropic({ apiKey });
}

const CLASSIFY_TOOL = {
  name: "record_classification",
  description: "Record the classification and extracted fields for a CA-firm client document.",
  input_schema: {
    type: "object" as const,
    properties: {
      documentType: {
        type: "string",
        description:
          "Short document type label, e.g. 'Purchase Invoice', 'Bank Statement', 'GSTR-2B', 'Sales Register'.",
      },
      confidence: { type: "number", description: "0 to 1 confidence in this classification." },
      extractedFields: {
        type: "object",
        description:
          "Key fields found in the document text, e.g. invoiceNumber, invoiceDate, amount, vendorName, gstin. Use null for fields not found.",
      },
      summary: { type: "string", description: "One sentence, human-readable summary." },
    },
    required: ["documentType", "confidence", "extractedFields", "summary"],
  },
};

const PRIORITY_TOOL = {
  name: "record_priority_explanation",
  description: "Record a natural-language explanation for why a compliance item is a priority.",
  input_schema: {
    type: "object" as const,
    properties: {
      headline: { type: "string", description: "Short, specific headline, under 12 words." },
      explanation: {
        type: "string",
        description: "1-2 sentences explaining why this needs attention now, referencing the concrete facts given.",
      },
      recommendedAction: { type: "string", description: "One concrete next action, imperative mood." },
    },
    required: ["headline", "explanation", "recommendedAction"],
  },
};

const GST_REVIEW_TOOL = {
  name: "record_gst_review",
  description:
    "Record a short review note on an already-recorded GST filing (date + ARN). Comment only on timeliness and data quality — never claim to verify the return's figures, which aren't available here.",
  input_schema: {
    type: "object" as const,
    properties: {
      headline: { type: "string", description: "Short, specific headline, under 12 words." },
      explanation: {
        type: "string",
        description: "1-2 sentences noting timeliness (on time/late by N days) and any ARN data-quality concern.",
      },
      recommendedAction: {
        type: "string",
        description: "One concrete next action, imperative mood (e.g. note late-fee risk, verify ARN on portal, no action needed).",
      },
    },
    required: ["headline", "explanation", "recommendedAction"],
  },
};

const ITR_REVIEW_TOOL = {
  name: "record_itr_review",
  description:
    "Record a short review note on a client's ITR filing status (Yes/No only, no filing date is tracked). Comment only on overdue risk when unfiled — never claim to know whether a filing was on time or late, that data isn't available.",
  input_schema: {
    type: "object" as const,
    properties: {
      headline: { type: "string", description: "Short, specific headline, under 12 words." },
      explanation: { type: "string", description: "1-2 sentences on the filing status and any overdue risk." },
      recommendedAction: {
        type: "string",
        description: "One concrete next action, imperative mood (e.g. follow up urgently, no action needed).",
      },
    },
    required: ["headline", "explanation", "recommendedAction"],
  },
};

class ClaudeProvider implements AIProvider {
  async classifyDocument(args: {
    fileName: string;
    mimeType: string;
    textContent: string;
  }): Promise<DocumentClassification> {
    const client = getClient();
    const truncated = args.textContent.slice(0, 12000);

    const response = await client.messages.create({
      model: MODEL,
      max_tokens: 1024,
      tools: [CLASSIFY_TOOL],
      tool_choice: { type: "tool", name: CLASSIFY_TOOL.name },
      messages: [
        {
          role: "user",
          content: `Classify this document for a Chartered Accountant firm's document management system.\n\nFile name: ${args.fileName}\nMIME type: ${args.mimeType}\n\nExtracted text (may be partial):\n"""\n${truncated}\n"""`,
        },
      ],
    });

    const toolUse = response.content.find((block) => block.type === "tool_use");
    if (!toolUse || toolUse.type !== "tool_use") {
      throw new Error("AI did not return a structured classification.");
    }
    return toolUse.input as DocumentClassification;
  }

  async explainPriority(input: PriorityInput): Promise<PriorityExplanation> {
    const client = getClient();

    const response = await client.messages.create({
      model: MODEL,
      max_tokens: 512,
      tools: [PRIORITY_TOOL],
      tool_choice: { type: "tool", name: PRIORITY_TOOL.name },
      messages: [
        {
          role: "user",
          content: `A CA firm's compliance pipeline ranked this item as a priority using deterministic rules (deadline proximity, missing documents). Write the explanation text only — do not re-rank or second-guess the priority itself.\n\nClient: ${input.clientName}\nCompliance type: ${input.complianceType}\nCurrent status: ${input.status}\nDue date: ${input.dueDate}\nDays until due: ${input.daysUntilDue}\nMissing documents: ${input.missingDocuments.length ? input.missingDocuments.join(", ") : "none"}`,
        },
      ],
    });

    const toolUse = response.content.find((block) => block.type === "tool_use");
    if (!toolUse || toolUse.type !== "tool_use") {
      throw new Error("AI did not return a structured explanation.");
    }
    return toolUse.input as PriorityExplanation;
  }

  async reviewGstFiling(input: GstFilingReviewInput): Promise<GstFilingReview> {
    const client = getClient();

    const response = await client.messages.create({
      model: MODEL,
      max_tokens: 512,
      tools: [GST_REVIEW_TOOL],
      tool_choice: { type: "tool", name: GST_REVIEW_TOOL.name },
      messages: [
        {
          role: "user",
          content: `A CA firm just recorded a GST filing in their compliance tracker. The timeliness fact below was computed by the system, not by you — write the review note only, don't recompute or contradict it.\n\nClient: ${input.clientName}\nReturn type: ${input.complianceType}\nPeriod: ${input.period}\nDue date: ${input.dueDate}\nFiling date: ${input.filingDate}\nARN: ${input.arn}\nDays late (negative/zero means on time or early): ${input.daysLateOrEarly}`,
        },
      ],
    });

    const toolUse = response.content.find((block) => block.type === "tool_use");
    if (!toolUse || toolUse.type !== "tool_use") {
      throw new Error("AI did not return a structured GST review.");
    }
    return toolUse.input as GstFilingReview;
  }

  async reviewItrFiling(input: ItrFilingReviewInput): Promise<ItrFilingReview> {
    const client = getClient();

    const response = await client.messages.create({
      model: MODEL,
      max_tokens: 512,
      tools: [ITR_REVIEW_TOOL],
      tool_choice: { type: "tool", name: ITR_REVIEW_TOOL.name },
      messages: [
        {
          role: "user",
          content: `A CA firm just recorded an ITR filing status in their compliance tracker. Only a Yes/No filed flag is tracked here (no filing date) — write the review note only, don't assume or invent a filing date.\n\nClient: ${input.clientName}\nAssessment year / period: ${input.period}\nDue date: ${input.dueDate}\nFiled: ${input.filed ? "Yes" : "No"}\nOverdue (due date has passed): ${input.overdue ? "Yes" : "No"}`,
        },
      ],
    });

    const toolUse = response.content.find((block) => block.type === "tool_use");
    if (!toolUse || toolUse.type !== "tool_use") {
      throw new Error("AI did not return a structured ITR review.");
    }
    return toolUse.input as ItrFilingReview;
  }
}

export const aiProvider: AIProvider = new ClaudeProvider();
