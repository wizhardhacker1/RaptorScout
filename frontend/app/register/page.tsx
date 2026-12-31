import { AuthCard } from "@/components/AuthCard";
import { RegisterForm } from "@/components/RegisterForm";

export default function RegisterPage() {
  return (
    <AuthCard title="Create account">
      <RegisterForm />
    </AuthCard>
  );
}
