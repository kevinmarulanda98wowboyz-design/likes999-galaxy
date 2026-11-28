import { useLocation } from "react-router-dom";
import { LoginScreen } from "../features/auth/LoginScreen";
import { RecoveryScreen } from "../features/auth/RecoveryScreen";
import { RegisterScreen } from "../features/auth/RegisterScreen";

export { NewPasswordScreen } from "../features/auth/NewPasswordScreen";
export { VerifyCodeScreen } from "../features/auth/VerifyCodeScreen";
export { PasswordResetSuccessScreen } from "../features/auth/PasswordResetSuccessScreen";

export function AuthPage() {
  const { pathname } = useLocation();
  if (pathname.endsWith("/recuperar")) return <RecoveryScreen />;
  if (pathname.endsWith("/registro")) return <RegisterScreen />;
  return <LoginScreen />;
}

export const RecoverPage = RecoveryScreen;
