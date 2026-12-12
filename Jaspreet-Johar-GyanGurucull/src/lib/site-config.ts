export const siteConfig = {
  name: "Gyan Gurucull",
  tagline: "An Initiative by CA J S Johar",
  // Replace this placeholder with the WhatsApp number in international format, digits only.
  whatsappNumber: "919999999999",
  whatsappMessage: "Hello Gyan Gurucull, how can you help me?",
  upiId: "jaspreetjohar-1@okhdfcbank",
  payeeName: "Gyan Gurucull",
  social: {
    youtube: "https://www.youtube.com/@GyanGurucull",
    instagram: "https://www.instagram.com/gyangurucull/",
    facebook: "https://www.facebook.com/gyangurucull",
    twitter: "https://x.com/gyangurucull",
  },
} as const;

export function upiLink(amount: 500 | 1000 | 499, note: "Doubt Session" | "MCQ Course Unlock") {
  const params = new URLSearchParams({
    pa: siteConfig.upiId,
    pn: siteConfig.payeeName,
    am: String(amount),
    cu: "INR",
    tn: note,
  });
  return `upi://pay?${params.toString()}`;
}
