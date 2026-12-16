import { RequireAuth } from "@/components/auth/require-auth";
import { PageContainer } from "@/components/layout/page-header";

/** Signed-in area. Pages that need a higher role wrap themselves in <RequireAuth role>. */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <PageContainer>
      <RequireAuth>{children}</RequireAuth>
    </PageContainer>
  );
}
