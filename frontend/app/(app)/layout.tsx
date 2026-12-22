
import { SiteHeader } from "@/components/site-header";
import { AISchoolAssistant } from "@/components/ai-school-assistant";

export default function AppLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <>
      <SiteHeader />

      <main>{children}</main>

      <AISchoolAssistant />
    </>
  );
}
