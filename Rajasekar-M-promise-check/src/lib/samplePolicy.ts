/**
 * Built-in fictitious health insurance policy for demo/testing.
 * Contains realistic dummy personal details so visitors can see
 * browser-side masking work in Step 3 before anything is sent.
 */
export const SAMPLE_FILE_NAME = 'SAMPLE_Suraksha_Plus_Health_Policy.pdf';

export const SAMPLE_PAGE_COUNT = 4;

export function getSampleReceivedDateIso(): string {
  // 12 calendar days ago so the 30-day free-look badge shows 18 days left.
  const now = new Date();
  const sampleDate = new Date(
    Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - 12)
  );
  const y = sampleDate.getUTCFullYear();
  const m = String(sampleDate.getUTCMonth() + 1).padStart(2, '0');
  const d = String(sampleDate.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export const SAMPLE_POLICY_TEXT = `[[PAGE 1]]
SAMPLE POLICY DOCUMENT - FICTITIOUS DATA FOR DEMONSTRATION ONLY
Name of the Product: Suraksha Plus Family Floater Plan
Insured Name: Aarav Mehta
Policy No: POL/2026/00099988
Mobile: +91 98000 12345
Email: aarav.mehta.sample@example.com
PAN: ABCDE1234F
Aadhaar: 4123 4567 8910
Date of Birth: 15/06/1988
Address: 42 Sample Park Lane, Shivaji Nagar
Pune, Maharashtra 411005
Sum Insured: Rs. 5,00,000 (Five Lakhs Only)
Policy Period: 1 Year
Free-Look Period: You have a period of 30 days from the date of receipt of the policy document to review the terms and conditions. If you are not satisfied, you may return the policy for cancellation and refund subject to applicable deductions as stated in this document.

[[PAGE 2]]
Clause 2.1 Room Rent, Boarding and Nursing Expenses
Room Rent, Boarding and Nursing Expenses as provided by the Hospital shall be covered up to 1% of the Sum Insured per day for a normal room and up to 2% of the Sum Insured per day for an Intensive Care Unit (ICU). If the Insured Person chooses a room category higher than the eligible room rent limit, all associated medical expenses including doctor fees and surgery charges shall be paid proportionately in the same ratio as the eligible room rent to the actual room rent charged.

Clause 2.2 Cashless Hospitalisation Facility
Cashless treatment is available only at Network Hospitals empanelled with the Company or its Third Party Administrator (TPA) as listed on the Company website at the time of admission. Treatment taken at non-network hospitals shall be processed only on a reimbursement basis subject to policy terms, conditions, and submission of original bills.

Clause 2.3 Non-Medical Expenses and Consumables
Expenses for non-medical items and consumables such as gloves, masks, syringes, cotton, bandages, admission fees, registration charges, toiletries, and administrative fees are excluded and shall not be payable under this Policy. Therefore, the Policy does not pay the full hospital bill where such non-payable items or proportionate deductions apply.

[[PAGE 3]]
Clause 4.1 Initial Waiting Period (30 Days)
Expenses related to the treatment of any Illness within 30 days from the first Policy commencement date shall be excluded except claims arising due to an Accident, provided the same are covered under the Policy.

Clause 4.2 Specified Disease and Procedure Waiting Period (24 Months)
Expenses related to the treatment of Cataract, Benign Prostatic Hypertrophy, Hysterectomy, Hernia, Hydrocele, Fistula in anus, Piles, Sinusitis, Joint Replacement or Knee Replacement surgery (other than caused by accident), and treatment of stones in urinary or biliary systems shall be excluded until the expiry of 24 months of continuous coverage from the date of inception of the first Policy.

Clause 4.3 Pre-Existing Diseases (36 Months)
Expenses related to the treatment of a Pre-Existing Disease and its direct complications shall be excluded until the expiry of 36 months of continuous coverage after the date of inception of the first Policy with the Company.

Clause 4.4 Co-Payment for Senior Citizens
A mandatory co-payment of 20% shall apply to every admissible claim for any Insured Person who is aged 61 years or above at the time of policy inception or renewal. The Insured Person shall bear this 20% share from their own pocket.

[[PAGE 4]]
Clause 5.1 Maternity Expenses
Maternity expenses for up to two deliveries or terminations are covered only after a waiting period of 36 months of continuous coverage from the first Policy start date. Maternity benefit is subject to a maximum sub-limit of Rs. 35,000 for normal delivery and Rs. 50,000 for caesarean delivery.

Clause 5.2 Ambulance Charges
Emergency road ambulance expenses to transport the Insured Person to the nearest hospital are covered up to Rs. 2,000 per hospitalisation, subject to admission as an inpatient.

Clause 6.1 Permanent Exclusions
This Policy excludes expenses arising from cosmetic or plastic surgery (unless required due to accident or burns), dental treatment (unless requiring hospitalisation due to accident), routine eye check-ups, spectacles, contact lenses, hearing aids, and treatment taken outside India.`;
