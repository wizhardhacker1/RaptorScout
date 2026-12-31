import { AuthCard } from "@/components/AuthCard";
import { MfaSetupForm } from "@/components/MfaSetupForm";

export default function MFASetupPage() {
  return (
    <AuthCard title="Set up MFA">
      <MfaSetupForm />
    </AuthCard>
  );
}
