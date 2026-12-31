import { AuthCard } from "@/components/AuthCard";
import { ChangePasswordForm } from "@/components/ChangePasswordForm";

export default function ChangePasswordPage() {
  return (
    <AuthCard title="Choose a new password">
      <ChangePasswordForm />
    </AuthCard>
  );
}
