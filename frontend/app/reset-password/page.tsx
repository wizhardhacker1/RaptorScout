import { Suspense } from "react";
import { AuthCard } from "@/components/AuthCard";
import { ResetPasswordForm } from "@/components/ResetPasswordForm";

export default function ResetPasswordPage() {
  return (
    <AuthCard title="Choose a new password">
      <Suspense fallback={<p className="text-sm text-mute">Loading reset form</p>}>
        <ResetPasswordForm />
      </Suspense>
    </AuthCard>
  );
}
