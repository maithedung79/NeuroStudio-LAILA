import { AuthForm, type FormProps } from './AuthForm';

export function LoginForm(props: FormProps) {
  return (
    <AuthForm {...props} mode="login" fields={[
      { name: 'identifier', autoComplete: 'username' },
      { name: 'password', type: 'password', autoComplete: 'current-password' },
    ]} />
  );
}
