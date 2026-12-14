import { AuthForm, type FormProps } from './AuthForm';

export function RegisterForm(props: FormProps) {
  return (
    <AuthForm {...props} mode="register" fields={[
      { name: 'username', autoComplete: 'username' },
      { name: 'email', type: 'email', autoComplete: 'email' },
      { name: 'display_name', autoComplete: 'name' },
      { name: 'password', type: 'password', autoComplete: 'new-password' },
      { name: 'confirmPassword', type: 'password', autoComplete: 'new-password' },
    ]} />
  );
}
