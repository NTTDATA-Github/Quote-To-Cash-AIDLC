import { Navigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { BrandMark, Button, ErrorText, Field, Panel, Stack, TextInput } from "@/components";
import { useAuth } from "@/auth/AuthContext";
import styles from "./LoginPage.module.css";

export function LoginPage() {
  const { isAuthenticated, isLoading, error, signIn } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  if (isAuthenticated) return <Navigate to="/" />;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void signIn(username, password);
  }

  return (
    <div className={styles.screen}>
      <div className={styles.glow} aria-hidden="true" />
      <div className={styles.content}>
        <div className={styles.brand}>
          <BrandMark />
        </div>
        <div className={styles.card}>
          <Panel title="Sign in">
            <p className={styles.lead}>Sign in with your back-office account to open the admin console.</p>
            <form onSubmit={handleSubmit}>
              <Stack gap="md">
                <Field label="Username">
                  <TextInput
                    value={username}
                    onChange={(e) => {
                      setUsername(e.target.value);
                    }}
                    autoComplete="username"
                    required
                  />
                </Field>
                <Field label="Password">
                  <TextInput
                    type="password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                    }}
                    autoComplete="current-password"
                    required
                  />
                </Field>
                {error && <ErrorText>{error}</ErrorText>}
                <Button variant="primary" type="submit" disabled={isLoading}>
                  {isLoading ? "Signing in…" : "Sign in"}
                </Button>
              </Stack>
            </form>
          </Panel>
        </div>
      </div>
    </div>
  );
}
