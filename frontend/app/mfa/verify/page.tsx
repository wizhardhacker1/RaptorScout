import { AuthCard } from "@/components/AuthCard";
import { MfaVerifyForm } from "@/components/MfaVerifyForm";

export default function MFAVerifyPage() {
  return (
    <AuthCard title="Verify MFA">
      <MfaVerifyForm />
    </AuthCard>
  );
}
