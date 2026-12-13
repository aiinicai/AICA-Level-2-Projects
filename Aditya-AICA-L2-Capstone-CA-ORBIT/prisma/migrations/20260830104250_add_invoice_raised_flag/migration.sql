-- AlterTable
ALTER TABLE "Client" ADD COLUMN     "invoiceRaised" BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN     "invoiceRaisedAt" TIMESTAMP(3);
