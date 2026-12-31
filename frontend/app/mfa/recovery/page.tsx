import { AuthCard } from "@/components/AuthCard";
import { MfaRecoveryForm } from "@/components/MfaRecoveryForm";

export default function MFARecoveryPage() {
  return (
    <AuthCard title="Recovery code">
      <MfaRecoveryForm />
    </AuthCard>
  );
}
