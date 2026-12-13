-- AlterEnum
ALTER TYPE "AIInteractionType" ADD VALUE 'GST_REVIEW';

-- AlterTable
ALTER TABLE "ComplianceItem" ADD COLUMN     "gstArn" TEXT,
ADD COLUMN     "gstFiled" BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN     "gstFilingDate" TIMESTAMP(3),
ADD COLUMN     "gstReviewNote" TEXT;
