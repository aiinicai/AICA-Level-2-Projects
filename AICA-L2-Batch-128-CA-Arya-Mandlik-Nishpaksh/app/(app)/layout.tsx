import { Suspense } from "react";
import { cookies } from "next/headers";
import { Toast } from "@/components/ui/Toast";
import { AppShell, SIDEBAR_COOKIE } from "@/components/shell/AppShell";
import { menuFor } from "@/lib/rules/navigation";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { FIRM_ROLE_LABEL, flagLabels, initials } from "@/lib/rules/roles";
import { getSettings, requirePerson } from "@/lib/session";

export default async function SignedInLayout({ children }: { children: React.ReactNode }) {
  const [person, settings, cookieStore] = await Promise.all([requirePerson(), getSettings(), cookies()]);
  const collapsed = cookieStore.get(SIDEBAR_COOKIE)?.value === "collapsed";

  return (
    <AppShell
      menu={menuFor(person, settings.riskPartnerLabel)}
      person={{
        name: person.full_name,
        email: person.email,
        initials: initials(person.full_name),
        roleLabel: FIRM_ROLE_LABEL[person.firm_role],
        flags: flagLabels(person, settings.riskPartnerLabel),
        designation: person.designation,
      }}
      firmLine={`${settings.firmName}, ${settings.firmDescription}`}
      footerRight={`Nishpaksh · ${settings.firmName}, ${settings.firmCity}`}
      disclaimer={settings.disclaimer}
      fyLabel={financialYearLabel(new Date(), settings.fyStartMonth)}
      initialCollapsed={collapsed}
    >
      <Suspense fallback={null}><Toast /></Suspense>
      {children}
    </AppShell>
  );
}
