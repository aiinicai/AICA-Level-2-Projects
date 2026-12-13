-- AlterEnum
ALTER TYPE "AIInteractionType" ADD VALUE 'ITR_REVIEW';

-- AlterTable
ALTER TABLE "ComplianceItem" ADD COLUMN     "itrFiled" BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN     "itrReviewNote" TEXT;
